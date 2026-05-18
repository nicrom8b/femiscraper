import time
from datetime import date
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urljoin, urlparse

import urllib3
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_DOMAIN = "https://eltribunodejujuy.com"
_NETLOC = "eltribunodejujuy.com"
BASE_URL = f"{_DOMAIN}/seccion/policiales"
MAX_PAGINAS = 200


class ElTribunoScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # cert chain de Cloudflare R2 falla con certifi pero es válido en el OS;
        # silenciamos verificación TLS en lugar de gestionar bundles distintos.
        self._session.verify = False

    @property
    def fuente(self) -> str:
        return "eltribuno"

    def _extraer_fecha_url(self, url: str) -> date | None:
        try:
            slug = url.rstrip("/").split("/")[-1]
            parts = slug.split("-")
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        except (IndexError, ValueError):
            return None

    def _links_listado(self, soup: BeautifulSoup) -> list[str]:
        items = soup.find_all("article", class_="nota") or soup.find_all("article")
        links: list[str] = []
        seen: set[str] = set()
        for item in items:
            a = item.find("a", href=True)
            if not a:
                continue
            url = urljoin(_DOMAIN, a["href"])
            if urlparse(url).netloc != _NETLOC:
                continue
            if url in seen:
                continue
            seen.add(url)
            links.append(url)
        return links

    def _parsear_articulo(self, url: str, html: str, fecha: date) -> RawArticle:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1", class_="articulo__titulo") or soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else ""
        cuerpo = soup.find("div", class_="articulo__cuerpo") or soup.find("article")
        contenido_crudo = str(cuerpo) if cuerpo else ""
        paragraphs = cuerpo.find_all("p") if cuerpo else []
        contenido = "\n\n".join(
            p.get_text().strip() for p in paragraphs if p.get_text().strip()
        )
        return RawArticle(
            url=url,
            titulo=titulo,
            contenido=contenido,
            contenido_crudo=contenido_crudo,
            fecha=fecha,
            fuente=self.fuente,
        )

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        processed: set[str] = set()
        for pagina in range(1, MAX_PAGINAS + 1):
            url_listado = BASE_URL if pagina == 1 else f"{BASE_URL}/{pagina}"
            if pagina > 1:
                time.sleep(self.delay_pagina)
            html = self._get(url_listado)
            soup = BeautifulSoup(html, "html.parser")
            links = self._links_listado(soup)
            if not links:
                return
            if all(url in processed for url in links):
                return  # paginación cíclica — el sitio repite contenido
            tuvo_fecha_valida = False
            for url in links:
                processed.add(url)
                fecha = self._extraer_fecha_url(url)
                if fecha is None:
                    continue
                tuvo_fecha_valida = True
                if fecha < self.fecha_limite:
                    return
                if repo is not None and repo.existe(url):
                    continue
                html_art = self._get(url)
                yield self._parsear_articulo(url, html_art, fecha)
            if not tuvo_fecha_valida:
                return

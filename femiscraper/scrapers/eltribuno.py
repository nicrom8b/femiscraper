import time
from datetime import date
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from loguru import logger

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://www.eltribuno.com/jujuy/policiales"
_DOMAIN = "https://www.eltribuno.com"


class ElTribunoScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # eltribuno.com usa cert auto-firmado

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
        items = soup.find_all("article") or soup.find_all(class_="article-item")
        links = []
        for item in items:
            a = item.find("a")
            if a and a.get("href"):
                href = a["href"]
                if href.startswith("/") and not href.startswith("/jujuy/"):
                    href = "/jujuy" + href
                links.append(urljoin(_DOMAIN, href))
        return links

    def _titulo_listado(self, item: object) -> str:
        tag = item.find("h2") or item.find("h3") or item.find(class_="title")
        return tag.get_text(strip=True) if tag else ""

    def _parsear_articulo(self, url: str, html: str, fecha: date) -> RawArticle:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else ""
        article = soup.find("article")
        contenido_crudo = str(article) if article else ""
        paragraphs = article.find_all("p") if article else []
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
        pagina = 1
        while True:
            url_listado = BASE_URL if pagina == 1 else f"{BASE_URL}/{pagina}"
            if pagina > 1:
                time.sleep(self.delay_pagina)
            html = self._get(url_listado)
            soup = BeautifulSoup(html, "html.parser")
            links = self._links_listado(soup)
            if not links:
                break
            for url in links:
                fecha = self._extraer_fecha_url(url)
                if fecha is None:
                    logger.warning("URL sin fecha parseable: {}", url)
                    continue
                if fecha < self.fecha_limite:
                    return
                if repo is not None and repo.existe(url):
                    continue
                html_art = self._get(url)
                yield self._parsear_articulo(url, html_art, fecha)
            pagina += 1

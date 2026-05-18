import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

import requests
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://portaldelnortejujuy.com.ar"
LISTADO_URL = f"{BASE_URL}/category/policiales"

_DATE_RE = re.compile(r"/(\d{4})/(\d{2})/(\d{2})/")


class PortalDelNorteScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # cert auto-firmado

    @property
    def fuente(self) -> str:
        return "portaldelnorte"

    def _url_pagina(self, n: int) -> str:
        return LISTADO_URL if n == 1 else f"{LISTADO_URL}/page/{n}/"

    def _fecha_desde_url(self, url: str) -> date | None:
        m = _DATE_RE.search(url)
        if not m:
            return None
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None

    def _links_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        seen: set[str] = set()
        urls = []
        for art in soup.find_all("article"):
            a = art.find("a", href=True)
            if not a:
                continue
            href = a["href"]
            if href.startswith(BASE_URL) and href not in seen:
                seen.add(href)
                urls.append(href)
        return urls

    def _parsear_articulo(self, url: str, html: str, fecha: date) -> RawArticle:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else url.split("/")[-2]
        content_div = soup.select_one("div.entry-content")
        if content_div:
            contenido = "\n\n".join(
                p.get_text(strip=True)
                for p in content_div.find_all("p")
                if p.get_text(strip=True)
            )
            contenido_crudo = str(content_div)
        else:
            contenido = ""
            contenido_crudo = ""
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
            try:
                response = self._session.get(
                    self._url_pagina(pagina), timeout=self.timeout
                )
                if response.status_code == 404:
                    break
                response.raise_for_status()
            except requests.HTTPError:
                break

            urls = self._links_listado(response.text)
            if not urls:
                break

            parar = False
            for url in urls:
                fecha = self._fecha_desde_url(url)
                if fecha is not None and fecha < self.fecha_limite:
                    parar = True
                    break
                if repo is not None and repo.existe(url):
                    continue
                html = self._get(url)
                fecha_final = fecha or self.fecha_limite
                art = self._parsear_articulo(url, html, fecha_final)
                yield art

            if parar:
                break
            pagina += 1
            time.sleep(self.delay_pagina)

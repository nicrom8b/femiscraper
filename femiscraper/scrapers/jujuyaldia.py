import time
from datetime import date
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://www.jujuyaldia.com.ar/"
LISTADO_URL = f"{BASE_URL}category/policiales"


class JujuyAlDiaScraper(BaseScraper):

    def __init__(self, fecha_limite: date, **kwargs):
        super().__init__(fecha_limite=fecha_limite, **kwargs)
        self._session.verify = False  # jujuyaldia.com.ar usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "jujuyaldia"

    def _url_pagina(self, n: int) -> str:
        return LISTADO_URL if n == 1 else f"{LISTADO_URL}/page/{n}/"

    def _fecha_desde_url(self, url: str) -> date | None:
        parts = urlparse(url).path.strip("/").split("/")
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
            try:
                return date(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                return None
        return None

    def _links_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        seen: set[str] = set()
        urls = []
        for article in soup.select("article.l-post.small-post"):
            for a in article.find_all("a", href=True):
                href = a["href"]
                if "/" not in urlparse(href).path:
                    continue
                path = urlparse(href).path
                if any(seg.isdigit() for seg in path.strip("/").split("/")[:1]):
                    if href not in seen:
                        seen.add(href)
                        urls.append(href)
                        break
        return urls

    def _parsear_articulo(self, url: str, html: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")

        h1 = soup.find("h1", class_="entry-title") or soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else ""

        content_div = soup.find("div", class_="entry-content")
        if content_div is None:
            return None

        contenido_crudo = str(content_div)
        contenido = "\n\n".join(
            p.get_text(strip=True)
            for p in content_div.find_all("p")
            if p.get_text(strip=True)
        )

        fecha = self._fecha_desde_url(url)
        if fecha is None:
            return None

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
                fecha_url = self._fecha_desde_url(url)
                if fecha_url is not None and fecha_url < self.fecha_limite:
                    parar = True
                    break
                if repo is not None and repo.existe(url):
                    continue
                html = self._get(url)
                art = self._parsear_articulo(url, html)
                if art is None:
                    continue
                yield art

            if parar:
                break
            pagina += 1
            time.sleep(self.delay_pagina)

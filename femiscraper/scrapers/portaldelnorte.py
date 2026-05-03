import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

import requests
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://portaldelnorte.com"
LISTADO_URL = f"{BASE_URL}/category/policiales"

# Tema MVP — contenido del artículo en div.mvp-post-soc-in, fecha en time[datetime]


class PortalDelNorteScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # portaldelnorte.com usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "portaldelnorte"

    def _url_pagina(self, n: int) -> str:
        return LISTADO_URL if n == 1 else f"{LISTADO_URL}/page/{n}/"

    def _links_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        _section = f"{BASE_URL}/policiales"
        seen: set[str] = set()
        urls = []
        for story in soup.select("div.mvp-post-add-story"):
            for a in story.find_all("a", href=True):
                href = a["href"]
                if "/author/" in href or "/category/" in href:
                    continue
                # Skip section landing pages (both /category/policiales and /policiales/)
                if href.rstrip("/") in (LISTADO_URL.rstrip("/"), _section):
                    continue
                # Only accept same-domain article URLs
                if href.startswith(BASE_URL) and href not in seen:
                    seen.add(href)
                    urls.append(href)
                    break  # only first article link per story block
        return urls

    def _parsear_articulo(self, url: str, html: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")

        t = soup.find("time", datetime=True)
        if not t:
            return None
        try:
            fecha = date.fromisoformat(t["datetime"][:10])
        except (ValueError, TypeError):
            return None

        h1 = soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else ""

        content_div = soup.select_one("div.mvp-post-soc-in")
        if content_div is None:
            return None

        contenido_crudo = str(content_div)
        contenido = "\n\n".join(
            p.get_text(strip=True)
            for p in content_div.find_all("p")
            if p.get_text(strip=True)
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
                if repo is not None and repo.existe(url):
                    continue
                html = self._get(url)
                art = self._parsear_articulo(url, html)
                if art is None:
                    continue
                if art.fecha < self.fecha_limite:
                    parar = True
                    break
                yield art

            if parar:
                break
            pagina += 1
            time.sleep(self.delay_pagina)

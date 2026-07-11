import json
import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

POLICIALES_URL = "https://www.somosjujuy.com.ar/policiales/"

_RE_ARTICULO = re.compile(r"-n\d+$")


class SomosJujuyScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # somosjujuy.com.ar usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "somosjujuy"

    def _extraer_links(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        hrefs = [
            a["href"]
            for a in soup.select('a[href*="/policiales/"]')
            if a.get("href") and _RE_ARTICULO.search(a["href"])
        ]
        return list(dict.fromkeys(hrefs))

    def _parse_articulo(self, html: str, url: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")
        fecha: date | None = None
        titulo: str | None = None

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    data = next(
                        (d for d in data if d.get("@type") == "NewsArticle"), {}
                    )
                if data.get("@type") == "NewsArticle":
                    raw_fecha = data.get("datePublished", "")
                    if raw_fecha:
                        fecha = date.fromisoformat(raw_fecha[:10])
                    titulo = data.get("headline") or titulo
                    break
            except (json.JSONDecodeError, ValueError):
                continue

        if fecha is None:
            return None

        if titulo is None:
            h1 = soup.find("h1", class_="tit-ficha")
            titulo = h1.get_text(strip=True) if h1 else url.split("/")[-2]

        content_div = soup.find("article", class_="content")
        if content_div:
            paragraphs = content_div.find_all("p")
            contenido = "\n\n".join(
                p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)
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
        last_links: list[str] = []
        while True:
            url_listado = (
                POLICIALES_URL if pagina == 1 else f"{POLICIALES_URL}?p={pagina}"
            )
            html = self._get(url_listado)
            links = self._extraer_links(html)
            if links == last_links:
                break
            last_links = links
            stop = False
            pagina_toda_conocida = True
            for href in links:
                if repo is not None and repo.existe(href):
                    continue
                pagina_toda_conocida = False
                art_html = self._get(href)
                articulo = self._parse_articulo(art_html, href)
                if articulo is None:
                    continue
                if articulo.fecha < self.fecha_limite:
                    stop = True
                    break
                yield articulo
            if stop or (repo is not None and pagina_toda_conocida):
                break
            pagina += 1
            time.sleep(self.delay_pagina)

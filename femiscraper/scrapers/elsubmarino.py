import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

import dateparser
import requests
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://elsubmarinojujuy.com.ar/tag/{tag}/"
TAGS = ["femicidio", "violencia-de-genero"]


class ElSubmarinoScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # elsubmarinojujuy.com.ar usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "elsubmarino"

    def _url_pagina(self, tag: str, n: int) -> str:
        base = BASE_URL.format(tag=tag)
        return base if n == 1 else f"{base}page/{n}/"

    def _parsear_fecha_listado(self, article_el) -> date | None:
        tag = article_el.select_one("span.tie-date")
        if not tag:
            return None
        try:
            parsed = dateparser.parse(tag.get_text(strip=True), languages=["es"])
            return parsed.date() if parsed else None
        except Exception:
            return None

    def _links_y_fechas_listado(self, html: str) -> list[tuple[str, date | None]]:
        soup = BeautifulSoup(html, "html.parser")
        results = []
        for art in soup.select("article.item-list"):
            a = art.select_one("h2.post-box-title a") or art.select_one("h2 a")
            if not a or not a.get("href"):
                continue
            fecha = self._parsear_fecha_listado(art)
            results.append((a["href"], fecha))
        return results

    def _parsear_articulo(self, url: str, html: str, fecha: date) -> RawArticle:
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.select_one("h1.post-title")
        titulo = h1.get_text(strip=True) if h1 else url.split("/")[-2]
        entry = soup.select_one("div.entry")
        if entry:
            paragraphs = entry.find_all("p")
            contenido = "\n\n".join(
                p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)
            )
            contenido_crudo = str(entry)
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
        seen: set[str] = set()
        for tag in TAGS:
            pagina = 1
            while True:
                url_listado = self._url_pagina(tag, pagina)
                try:
                    response = self._session.get(url_listado, timeout=self.timeout)
                    if response.status_code == 404:
                        break
                    response.raise_for_status()
                except requests.HTTPError:
                    break

                items = self._links_y_fechas_listado(response.text)
                if not items:
                    break

                stop = False
                for url, fecha_listado in items:
                    if fecha_listado is not None and fecha_listado < self.fecha_limite:
                        stop = True
                        break
                    if url in seen:
                        continue
                    seen.add(url)
                    if repo is not None and repo.existe(url):
                        continue
                    art_html = self._get(url)
                    fecha_final = fecha_listado or date.today()
                    if fecha_final < self.fecha_limite:
                        stop = True
                        break
                    yield self._parsear_articulo(url, art_html, fecha_final)

                if stop:
                    break

                pagina += 1
                time.sleep(self.delay_pagina)

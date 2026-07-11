import json
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://www.jujuyalmomento.com/contenidos/policiales.html"


class JujuyAlMomentoScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # jujuyalmomento.com usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "jujuyalmomento"

    def _url_pagina(self, n: int) -> str:
        return BASE_URL if n == 1 else f"{BASE_URL}?page={n}"

    def _links_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        return list(
            dict.fromkeys(
                a["href"]
                for a in soup.select('a[href*="-n"]')
                if a.get("href")
            )
        )

    def _parsear_json_ld(self, html: str) -> dict | None:
        soup = BeautifulSoup(html, "html.parser")
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    news = next(
                        (i for i in data if i.get("@type") == "NewsArticle"), None
                    )
                else:
                    news = data if data.get("@type") == "NewsArticle" else None
                if news:
                    return news
            except (json.JSONDecodeError, ValueError):
                continue
        return None

    def _parsear_articulo(self, url: str, html: str) -> RawArticle | None:
        news = self._parsear_json_ld(html)
        if not news:
            return None

        raw_fecha = news.get("datePublished", "")
        try:
            fecha = date.fromisoformat(raw_fecha[:10])
        except (ValueError, TypeError):
            return None

        titulo = news.get("headline", "").strip() or url.split("/")[-1]
        contenido = news.get("articleBody", "").strip()

        soup = BeautifulSoup(html, "html.parser")
        body = soup.find("article", class_="article-body") or soup.find(
            "div", class_="article-content"
        )
        contenido_crudo = str(body) if body else ""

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
            html = self._get(self._url_pagina(pagina))
            links = self._links_listado(html)
            if not links or links == last_links:
                break
            last_links = links

            stop = False
            pagina_toda_conocida = True
            for url in links:
                if repo is not None and repo.existe(url):
                    continue
                pagina_toda_conocida = False
                art_html = self._get(url)
                articulo = self._parsear_articulo(url, art_html)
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

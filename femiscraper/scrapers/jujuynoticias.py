import inspect
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

# La sección policiales se carga via JS/isotope — el HTML estático no contiene artículos.
# Usamos WP REST API con búsqueda por keyword como alternativa: devuelve ~134 artículos
# que mencionan "policial" en título/contenido.
BASE_URL = "https://www.jujuynoticias.com.ar"
API_URL = f"{BASE_URL}/wp-json/wp/v2/posts"
API_PARAMS = {
    "search": "policial",
    "per_page": 100,
    "_fields": "link,date",
}

assert inspect.currentframe() is not None  # módulo cargado


class JujuyNoticiasScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # jujuynoticias.com.ar usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "jujuynoticias"

    def _parsear_articulo_desde_html(self, url: str, fecha: date, html: str) -> RawArticle:
        soup = BeautifulSoup(html, "html.parser")

        h1 = soup.select_one("h1.vw-post-title") or soup.select_one("h1")
        titulo = h1.get_text(strip=True) if h1 else url.split("/")[-2]

        contenedor = soup.select_one("div.vw-post-content") or soup.select_one("article")
        if contenedor:
            contenido_crudo = str(contenedor)
            contenido = "\n\n".join(
                p.get_text(strip=True)
                for p in contenedor.select("p")
                if p.get_text(strip=True)
            )
        else:
            contenido_crudo = ""
            contenido = ""

        return RawArticle(
            url=url,
            titulo=titulo,
            contenido=contenido,
            contenido_crudo=contenido_crudo,
            fecha=fecha,
            fuente=self.fuente,
        )

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        page = 1
        while True:
            resp = self._session.get(
                API_URL,
                params={**API_PARAMS, "page": page},
                timeout=self.timeout,
            )
            if resp.status_code == 400:
                break  # WP devuelve 400 cuando page > total_pages
            resp.raise_for_status()

            posts = resp.json()
            if not posts:
                break

            total_pages = int(resp.headers.get("X-WP-TotalPages", 1))

            parar = False
            for post in posts:
                url = post["link"]
                fecha = date.fromisoformat(post["date"][:10])

                if fecha < self.fecha_limite:
                    parar = True
                    break

                if repo is not None and repo.existe(url):
                    continue

                html = self._get(url)
                yield self._parsear_articulo_desde_html(url, fecha, html)

            if parar or page >= total_pages:
                break

            page += 1
            time.sleep(self.delay_pagina)

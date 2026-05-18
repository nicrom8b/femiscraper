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
WP_API_URL = f"{BASE_URL}wp-json/wp/v2/posts"
WP_CATEGORIA_POLICIALES = 6
WP_PER_PAGE = 100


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
        for article in soup.select("article.l-post"):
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

    def _articulo_desde_api(self, post: dict) -> RawArticle | None:
        url = post.get("link", "")
        fecha = self._fecha_desde_url(url)
        if fecha is None:
            try:
                fecha = date.fromisoformat(post.get("date", "")[:10])
            except (ValueError, TypeError):
                return None
        html_contenido = post.get("content", {}).get("rendered", "")
        soup = BeautifulSoup(html_contenido, "html.parser")
        contenido = "\n\n".join(
            p.get_text(strip=True)
            for p in soup.find_all("p")
            if p.get_text(strip=True)
        )
        titulo_html = post.get("title", {}).get("rendered", "")
        titulo = BeautifulSoup(titulo_html, "html.parser").get_text(strip=True)
        return RawArticle(
            url=url,
            titulo=titulo,
            contenido=contenido,
            contenido_crudo=html_contenido,
            fecha=fecha,
            fuente=self.fuente,
        )

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        # WP REST API filtrada por categoría "Policiales" (id=6) y fecha límite.
        # Mucho más eficiente que paginar el frontend HTML: 1 request = 100 artículos
        # con contenido incluido, evitando el límite de paginación de la página pública.
        pagina = 1
        while True:
            params = {
                "categories": WP_CATEGORIA_POLICIALES,
                "per_page": WP_PER_PAGE,
                "page": pagina,
                "orderby": "date",
                "order": "desc",
                "after": f"{self.fecha_limite.isoformat()}T00:00:00",
                "_fields": "id,date,link,title,content",
            }
            try:
                response = self._session.get(
                    WP_API_URL, params=params, timeout=self.timeout
                )
                if response.status_code == 400:
                    # WP devuelve 400 cuando se pide página > total_pages
                    break
                response.raise_for_status()
            except requests.HTTPError:
                break

            posts = response.json()
            if not posts:
                break

            for post in posts:
                url = post.get("link", "")
                if repo is not None and repo.existe(url):
                    continue
                art = self._articulo_desde_api(post)
                if art is None:
                    continue
                if art.fecha < self.fecha_limite:
                    return
                yield art

            total_pages = int(response.headers.get("X-WP-TotalPages", "0") or "0")
            if total_pages and pagina >= total_pages:
                break
            pagina += 1
            time.sleep(self.delay_pagina)

import json
import logging
import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

logger = logging.getLogger(__name__)

SITIO = "https://www.jujuyalmomento.com"
BASE_URL = f"{SITIO}/contenidos/policiales.html"
SECCION_POLICIALES = "policiales"  # `articleSection` del JSON-LD, sin distinguir mayúsculas

_RE_RANGO = re.compile(r"^(\d+)-(\d+)$")
_REDIRECCIONES = (301, 302, 303, 307, 308)


def parsear_rango_ids(texto: str) -> range:
    """`"DESDE-HASTA"` (ambos incluidos) → `range`. ValueError si es inválido."""
    m = _RE_RANGO.match(texto.strip())
    if not m:
        raise ValueError(f"Rango de ids inválido: {texto!r} (formato DESDE-HASTA)")
    desde, hasta = int(m.group(1)), int(m.group(2))
    if desde > hasta:
        raise ValueError(f"Rango de ids inválido: {texto!r} (DESDE > HASTA)")
    return range(desde, hasta + 1)


class JujuyAlMomentoScraper(BaseScraper):

    def __init__(self, ids: range | None = None, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # jujuyalmomento.com usa cert auto-firmado
        # Modo recuperación: recorrer ids correlativos (`-nNNNNNN`) en vez del
        # listado, que solo expone las últimas notas.
        self.ids = ids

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

    def _url_canonica(self, id_: int) -> str | None:
        """Resuelve `-n<ID>` a la URL canónica con un HEAD, sin bajar la nota.

        El sitio responde 301 a `/<tag>/<slug>-n<ID>`; un id inexistente
        redirige a la home (o da 404): None.
        """
        resp = self._pedido(
            "HEAD", f"{SITIO}/-n{id_}", estados_validos=(404, 410), allow_redirects=False
        )
        if resp.status_code not in _REDIRECCIONES:
            return None
        url = urljoin(f"{SITIO}/", resp.headers.get("Location", ""))
        return url if url.endswith(f"-n{id_}") else None

    def _seccion(self, html: str) -> str:
        news = self._parsear_json_ld(html) or {}
        seccion = news.get("articleSection", "")
        return seccion.strip().casefold() if isinstance(seccion, str) else ""

    def _scrape_ids(self, repo: "NoticiaRepository | None") -> Iterator[RawArticle]:
        assert self.ids is not None
        encontradas = 0
        for n, id_ in enumerate(self.ids, start=1):
            if n % 100 == 0:
                logger.info(
                    "jujuyalmomento: id %d (%d/%d), %d de Policiales",
                    id_, n, len(self.ids), encontradas,
                )
            url = self._url_canonica(id_)
            if url is None:
                continue
            if repo is not None and repo.existe(url):
                continue
            html = self._get(url)
            if self._seccion(html) != SECCION_POLICIALES:
                continue
            articulo = self._parsear_articulo(url, html)
            if articulo is None:
                continue
            if articulo.fecha < self.piso:
                continue
            if self.fecha_hasta is not None and articulo.fecha > self.fecha_hasta:
                continue
            encontradas += 1
            yield articulo
        logger.info(
            "jujuyalmomento: fin del recorrido de %d ids, %d de Policiales",
            len(self.ids), encontradas,
        )

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        if self.ids is not None:
            yield from self._scrape_ids(repo)
            return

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
                if articulo.fecha < self.piso:
                    stop = True
                    break
                yield articulo

            if stop or (repo is not None and pagina_toda_conocida):
                break
            pagina += 1
            time.sleep(self.delay_pagina)

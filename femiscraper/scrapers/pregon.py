import json
import logging
import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

import requests
from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

logger = logging.getLogger(__name__)

BASE_URL = "https://www.pregon.com.ar/Policial"
AJAX_URL = "https://www.pregon.com.ar/CalledConsultasExternas.php"
SITEMAP_URL = "https://www.pregon.com.ar/sitemap.xml"
NOTA_URL = "https://www.pregon.com.ar/nota"
SECCION_POLICIAL = "policial"  # `articleSection` del JSON-LD, sin distinguir mayúsculas
SECTION_ID = 91  # sección "Policial" en el CMS de Pregón

_AJAX_HEADERS = {
    "Content-Type": "application/json",
    "Referer": BASE_URL,
    "X-Requested-With": "XMLHttpRequest",
}

_RE_ID = re.compile(r"/nota/-?(\d+)/")
_RE_NOTA = re.compile(r"https://www\.pregon\.com\.ar/nota/-?\d+/\d{4}/\d{1,2}/[^\"'\s<>]+")
_RE_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
# Solo notas propias (id positivo); el año y el mes van en la URL.
_RE_NOTA_PROPIA = re.compile(r"^https://www\.pregon\.com\.ar/nota/(\d+)/(\d{4})/(\d{1,2})/")
_QUANTITY = 100  # batch grande para minimizar requests y llegar más atrás en histórico


class PregonScraper(BaseScraper):

    def __init__(self, sitemap: bool = False, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # pregon.com.ar usa cert auto-firmado
        # Modo recuperación: descubrir notas por el sitemap en vez del listado
        # (cuyo endpoint AJAX corta por límite de pedidos). Requiere ventana.
        if sitemap and self.fecha_desde is None:
            raise ValueError("pregon: el modo sitemap requiere fecha_desde")
        self.sitemap = sitemap

    @property
    def fuente(self) -> str:
        return "pregon"

    def _links_pagina_inicial(self, html: str) -> list[str]:
        # Selector original para la página inicial; en la respuesta AJAX
        # el wrapper es <article> y este selector queda en 0 — para esa
        # respuesta se usa _links_desde_html.
        soup = BeautifulSoup(html, "html.parser")
        links = []
        for h4 in soup.find_all("h4", class_="titulo"):
            a = h4.find("a")
            if a and a.get("href"):
                links.append(a["href"])
        if links:
            return list(dict.fromkeys(links))
        return self._links_desde_html(html)

    def _links_desde_html(self, html: str) -> list[str]:
        # Extracción robusta por regex: dedupica y captura el formato
        # /nota/<id>/<YYYY>/<MM>/<slug> regardless del wrapper HTML.
        encontrados = _RE_NOTA.findall(html)
        return list(dict.fromkeys(encontrados))

    def _construir_payload(self, ids_vistos: list[int]) -> dict:
        return {
            "action": "Lastest",
            "ContentsExist": ids_vistos,
            "quantity": _QUANTITY,
            "section": SECTION_ID,
        }

    def _url_desde_id(self, id: int) -> str:
        return f"https://www.pregon.com.ar/nota/{id}/"

    def _id_desde_url(self, url: str) -> int | None:
        m = _RE_ID.search(url)
        return int(m.group(1)) if m else None

    def _parsear_fecha_dd_mm_yyyy(self, fecha_str: str) -> date:
        partes = fecha_str.strip().split("-")
        if len(partes) != 3:
            raise ValueError(f"Formato inesperado: {fecha_str!r}")
        dia, mes, anio = partes
        return date(int(anio), int(mes), int(dia))

    def _parsear_articulo(self, url: str, html: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")
        news = None
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                items = data if isinstance(data, list) else [data]
                news = next((i for i in items if i.get("@type") == "NewsArticle"), None)
                if news:
                    break
            except (json.JSONDecodeError, ValueError):
                continue

        if not news:
            return None

        try:
            fecha = self._parsear_fecha_dd_mm_yyyy(news.get("datePublished", ""))
        except (ValueError, TypeError):
            return None

        h1 = soup.find("h1", class_="titulo")
        titulo = (
            h1.get_text(strip=True)
            if h1
            else news.get("headline", "").strip() or url.split("/")[-2]
        )

        texto_div = soup.find("div", class_="texto")
        if texto_div:
            paragraphs = texto_div.find_all("p")
            contenido = "\n\n".join(
                p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)
            )
            contenido_crudo = str(texto_div)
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

    def _notas_del_sitemap(self) -> list[tuple[int, str]]:
        """(id, url) de las notas propias cuyo mes cae en la ventana, sin repetir ids."""
        assert self.fecha_desde is not None
        lo = (self.fecha_desde.year, self.fecha_desde.month)
        tope = self.fecha_hasta or date.today()
        hi = (tope.year, tope.month)
        notas: dict[int, str] = {}
        for loc in _RE_LOC.findall(self._get(SITEMAP_URL)):
            m = _RE_NOTA_PROPIA.match(loc)
            if not m:
                continue
            id_, anio, mes = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if lo <= (anio, mes) <= hi:
                notas.setdefault(id_, loc)
        return sorted(notas.items())

    def _seccion(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
            except (json.JSONDecodeError, ValueError):
                continue
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and item.get("@type") == "NewsArticle":
                    seccion = item.get("articleSection", "")
                    return seccion.strip().casefold() if isinstance(seccion, str) else ""
        return ""

    def _scrape_sitemap(self, repo: "NoticiaRepository | None") -> Iterator[RawArticle]:
        notas = self._notas_del_sitemap()
        logger.info("pregon: %d notas propias del sitemap en la ventana", len(notas))
        encontradas = 0
        for n, id_url in enumerate(notas, start=1):
            id_, url = id_url
            if n % 25 == 0:
                logger.info(
                    "pregon: nota %d (%d/%d), %d de Policial", id_, n, len(notas), encontradas
                )
            # Por id y no por URL: el listado guarda a veces el slug truncado.
            if repo is not None and repo.existe_prefijo(f"{NOTA_URL}/{id_}/"):
                continue
            html = self._get(url)
            if self._seccion(html) != SECCION_POLICIAL:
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
            "pregon: fin del sitemap, %d notas revisadas, %d de Policial", len(notas), encontradas
        )

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        if self.sitemap:
            yield from self._scrape_sitemap(repo)
            return

        # En backfill (con ventana) NO se puede cortar cuando la primera página ya
        # es conocida: los artículos viejos están más abajo. Se pagina hasta el
        # piso de fechas o hasta que el endpoint deje de avanzar (estancamiento).
        backfill = self.fecha_desde is not None
        vistos_run: set[str] = set()

        # Página inicial
        html = self._get(BASE_URL)
        urls_iniciales = self._links_pagina_inicial(html)
        vistos_run.update(urls_iniciales)
        ids_vistos = [i for u in urls_iniciales if (i := self._id_desde_url(u))]

        stop = False
        pagina_toda_conocida = bool(urls_iniciales)
        for url in urls_iniciales:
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

        if stop or (not backfill and repo is not None and pagina_toda_conocida):
            return

        # Loop AJAX
        while True:
            time.sleep(self.delay_pagina)
            try:
                resp = self._session.post(
                    AJAX_URL,
                    json=self._construir_payload(ids_vistos),
                    headers={**self._session.headers, **_AJAX_HEADERS},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                data = resp.json()
            except (requests.RequestException, ValueError):
                # El CMS devuelve HTTP 400 / no-JSON bajo rate limit transitorio:
                # cortamos con lo ya recorrido en vez de abortar la corrida.
                logger.warning(
                    "pregon: el endpoint AJAX falló (¿rate limit?) — fin de la corrida"
                )
                return

            nuevas_urls = self._links_pagina_inicial(data.get("nota", ""))
            nuevos_ids = [int(i) for i in data.get("contenidos", [])]

            if not nuevas_urls:
                break

            if backfill:
                nuevas = [u for u in nuevas_urls if u not in vistos_run]
                if not nuevas:
                    # El endpoint repite la misma ventana: no hay más histórico accesible.
                    return
                vistos_run.update(nuevas_urls)

            ids_vistos = nuevos_ids

            pagina_toda_conocida = True
            for url in nuevas_urls:
                if repo is not None and repo.existe(url):
                    continue
                pagina_toda_conocida = False
                art_html = self._get(url)
                articulo = self._parsear_articulo(url, art_html)
                if articulo is None:
                    continue
                if articulo.fecha < self.piso:
                    return
                yield articulo

            if not backfill and repo is not None and pagina_toda_conocida:
                return

import gzip
import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://www.todojujuy.com"
SECCION_URL = f"{BASE_URL}/policiales"
SITEMAP_INDEX = f"{BASE_URL}/sitemap/news-full/sitemap-index.xml"
MAX_PAGINAS = 200

_RE_LOC = re.compile(r"<loc>(.*?)</loc>")
_RE_SUBMAP = re.compile(
    r"<loc>(https://www\.todojujuy\.com/sitemap/news-full/sitemap-(\d{4})(\d{2})\.xml\.gz)</loc>"
)

_MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}

_RE_FECHA = re.compile(r"(\d+)\s+de\s+(\w+)\s+de\s+(\d{4})")
_RE_LINK = re.compile(r"n\d+$")


class TodoJujuyScraper(BaseScraper):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._session.verify = False  # todojujuy.com usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "todojujuy"

    def _url_pagina(self, pagina: int) -> str:
        return SECCION_URL if pagina == 0 else f"{SECCION_URL}/{pagina}"

    def _parsear_fecha(self, text: str) -> date | None:
        m = _RE_FECHA.search(text)
        if not m:
            return None
        dia, mes_nombre, anio = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        mes = _MESES.get(mes_nombre)
        if mes is None:
            return None
        return date(anio, mes, dia)

    def _links_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        seen: set[str] = set()
        urls = []
        for a in soup.find_all("a", href=_RE_LINK):
            href = a["href"]
            if not href.startswith("http"):
                href = BASE_URL + href
            if href not in seen:
                seen.add(href)
                urls.append(href)
        return urls

    def _parsear_articulo(self, url: str, html: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")

        date_tag = soup.find("span", class_="news-headline__date")
        fecha = self._parsear_fecha(date_tag.get_text()) if date_tag else None
        if fecha is None:
            return None

        h1 = soup.find("h1", class_="news-headline__title")
        titulo = h1.get_text(strip=True) if h1 else ""

        content_div = soup.find(
            "div", class_=lambda c: c and "col-12" in c and "col-lg-8" in c
        )
        if content_div is None:
            return None

        contenido_crudo = str(content_div)
        parrafos = [
            p.get_text(strip=True)
            for p in content_div.find_all("p")
            if "Copyright" not in p.get_text() and "Sumate al Canal" not in p.get_text()
        ]
        contenido = "\n\n".join(p for p in parrafos if p)

        return RawArticle(
            url=url,
            titulo=titulo,
            contenido=contenido,
            contenido_crudo=contenido_crudo,
            fecha=fecha,
            fuente=self.fuente,
        )

    def _sub_sitemaps(self) -> list[tuple[int, int, str]]:
        xml = self._get(SITEMAP_INDEX)
        lo = (self.fecha_desde.year, self.fecha_desde.month)
        hi = self.fecha_hasta or date.today()
        hi = (hi.year, hi.month)
        subs = [
            (int(m.group(2)), int(m.group(3)), m.group(1))
            for m in _RE_SUBMAP.finditer(xml)
            if lo <= (int(m.group(2)), int(m.group(3))) <= hi
        ]
        return sorted(subs)

    def _scrape_sitemap(self, repo: "NoticiaRepository | None") -> Iterator[RawArticle]:
        for _anio, _mes, url_sub in self._sub_sitemaps():
            resp = self._get_optional(url_sub)
            if resp is None:
                continue  # mes sin sub-sitemap: no corta la corrida
            try:
                xml = gzip.decompress(resp.content).decode("utf-8", errors="replace")
            except OSError:
                continue
            urls = [loc for loc in _RE_LOC.findall(xml) if "/policiales/" in loc]
            for url_art in dict.fromkeys(urls):
                if repo is not None and repo.existe(url_art):
                    continue
                articulo = self._parsear_articulo(url_art, self._get(url_art))
                if articulo is None:
                    continue
                if articulo.fecha < self.piso:
                    continue
                if self.fecha_hasta is not None and articulo.fecha > self.fecha_hasta:
                    continue
                yield articulo

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        if self.fecha_desde is not None:
            yield from self._scrape_sitemap(repo)
            return

        for pagina in range(MAX_PAGINAS):
            html_listado = self._get(self._url_pagina(pagina))
            urls = self._links_listado(html_listado)
            if not urls:
                break

            parar = False
            pagina_toda_conocida = True
            for url_art in urls:
                if repo is not None and repo.existe(url_art):
                    continue
                pagina_toda_conocida = False

                html_art = self._get(url_art)
                articulo = self._parsear_articulo(url_art, html_art)

                if articulo is None:
                    continue
                if articulo.fecha < self.piso:
                    parar = True
                    break

                yield articulo

            if parar or (repo is not None and pagina_toda_conocida):
                break

            time.sleep(self.delay_pagina)

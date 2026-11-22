import re
import time
from datetime import date
from typing import TYPE_CHECKING, Iterator
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from femiscraper.scrapers.base import USER_AGENT_FEMISCRAPER, BaseScraper, RawArticle

if TYPE_CHECKING:
    from femiscraper.storage.repository import NoticiaRepository

BASE_URL = "https://www.quepasajujuy.com.ar"
LISTADO_URL = f"{BASE_URL}/category/policiales"

_MESES_ABREV = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4,
    "may": 5, "jun": 6, "jul": 7, "ago": 8,
    "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}


class QuePasaJujuyScraper(BaseScraper):

    def __init__(self, **kwargs):
        # El sitio responde 403 a los User-Agent de navegador (desde el
        # 2026-11-12) y acepta uno que se identifica; su robots.txt permite todo.
        kwargs.setdefault("user_agent", USER_AGENT_FEMISCRAPER)
        super().__init__(**kwargs)
        self._session.verify = False  # quepasajujuy.com.ar usa cert auto-firmado

    @property
    def fuente(self) -> str:
        return "quepasajujuy"

    def _parsear_fecha(self, text: str) -> date | None:
        # Formato: "19 Abr 2026" o "3 de mayo de 2026"
        parts = text.strip().split()
        if len(parts) >= 3:
            try:
                dia = int(parts[0])
                mes_str = parts[1].lower().rstrip(".")
                # Quitar "de" si está entre día y mes
                if mes_str == "de" and len(parts) >= 4:
                    mes_str = parts[2].lower().rstrip(".")
                    anio = int(parts[-1])
                else:
                    anio = int(parts[-1])
                mes = _MESES_ABREV.get(mes_str[:3])
                if mes and 2000 <= anio <= 2100:
                    return date(anio, mes, dia)
            except (ValueError, IndexError):
                pass
        return None

    def _parse_listado(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        seen: set[str] = set()
        urls = []
        for art in soup.select("article.item.news.withlink"):
            a = art.find("a", href=True)
            if not a:
                continue
            url = urljoin(BASE_URL, a["href"])
            if url not in seen:
                seen.add(url)
                urls.append(url)
        return urls

    def _parse_articulo(self, url: str, html: str) -> RawArticle | None:
        soup = BeautifulSoup(html, "html.parser")

        t = soup.find("time")
        fecha = self._parsear_fecha(t.get_text(strip=True)) if t else None
        if fecha is None:
            return None

        h1 = soup.find("h1")
        titulo = h1.get_text(strip=True) if h1 else ""

        content_div = soup.select_one("div.content.vsmcontent")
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

    def _data_url_ver_mas(self, html: str) -> str | None:
        """`URL?DATOS` del botón "Ver más" (página inicial o respuesta de un "Ver más")."""
        soup = BeautifulSoup(html, "html.parser")
        boton = soup.find(attrs={"data-type": "button", "data-url": True})
        if boton is not None:
            return boton["data-url"]
        boton = soup.find("button", id=re.compile(r"^section-button-"))
        if boton is not None and boton.parent is not None:
            return boton.parent.get("data-url")
        return None

    def _post_ver_mas(self, data_url: str) -> str:
        url, _, datos = data_url.partition("?")
        respuesta = self._session.post(
            urljoin(BASE_URL, url),
            data=datos,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=self.timeout,
        )
        respuesta.raise_for_status()
        return respuesta.text

    def scrape(self, repo: "NoticiaRepository | None" = None) -> Iterator[RawArticle]:
        # Desde el 2026-11-12 el sitio ignora `?page=N` (devuelve siempre la
        # primera página). Se pagina como el botón "Ver más": POST de los datos
        # de su `data-url`; cada respuesta trae notas y el `data-url` siguiente.
        # En backfill (`--desde`) no se corta en una página ya guardada: el
        # hueco a recuperar puede estar debajo. Se corta por fecha (`piso`).
        backfill = self.fecha_desde is not None
        html_listado = self._get(LISTADO_URL)
        seen: set[str] = set()
        while True:
            urls = self._parse_listado(html_listado)
            new_urls = [u for u in urls if u not in seen]
            if not new_urls:
                break
            seen.update(new_urls)

            parar = False
            pagina_toda_conocida = True
            for url_art in new_urls:
                if repo is not None and repo.existe(url_art):
                    continue
                pagina_toda_conocida = False
                html_art = self._get(url_art)
                raw = self._parse_articulo(url_art, html_art)
                if raw is None:
                    continue
                if raw.fecha < self.piso:
                    parar = True
                    break
                yield raw

            if parar or (not backfill and repo is not None and pagina_toda_conocida):
                break
            data_url = self._data_url_ver_mas(html_listado)
            if not data_url:
                break
            time.sleep(self.delay_pagina)
            html_listado = self._post_ver_mas(data_url)

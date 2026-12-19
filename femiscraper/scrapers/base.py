import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Iterator

import requests

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# User-Agent que se identifica como lo que es. Para medios que bloquean los de
# navegador (quepasajujuy, desde el 2026-11-12, responde 403 a cualquier Chrome).
USER_AGENT_FEMISCRAPER = "femiscraper/1.0 (investigación académica UNJu)"

_RETRY_BACKOFFS = [5, 15, 45]


@dataclass
class RawArticle:
    url: str
    titulo: str
    contenido: str
    contenido_crudo: str
    fecha: date
    fuente: str


class BaseScraper(ABC):
    def __init__(
        self,
        fecha_limite: date,
        delay_articulo: float = 2.0,
        delay_pagina: float = 3.0,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: int = 15,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
    ) -> None:
        self.fecha_limite = fecha_limite
        self.fecha_desde = fecha_desde
        self.fecha_hasta = fecha_hasta
        self.delay_articulo = delay_articulo
        self.delay_pagina = delay_pagina
        self.user_agent = user_agent
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent})

    @property
    def piso(self) -> date:
        """Fecha mínima efectiva: la ventana histórica si se pidió, si no el límite diario.

        Los scrapers usan `piso` (no `fecha_limite`) en su condición de corte para
        que una corrida de backfill pagine más atrás sin alterar `FECHA_LIMITE`.
        """
        return self.fecha_desde or self.fecha_limite

    @property
    @abstractmethod
    def fuente(self) -> str:
        """ID canónico del medio — coincide con Noticia.fuente."""

    @abstractmethod
    def scrape(self) -> Iterator[RawArticle]:
        """Yield artículos uno a uno; nunca acumula en memoria."""

    def _pedido(
        self,
        metodo: str,
        url: str,
        estados_validos: tuple[int, ...] = (),
        **kwargs,
    ) -> requests.Response:
        """Pedido con reintentos y backoff; devuelve la respuesta completa.

        `estados_validos` son códigos de error que se devuelven sin reintentar
        (p. ej. un 404 esperable al recorrer ids correlativos).
        """
        last_error: Exception | None = None
        for backoff in [0, *_RETRY_BACKOFFS]:
            if backoff > 0:
                time.sleep(backoff)
            try:
                response = self._session.request(metodo, url, timeout=self.timeout, **kwargs)
                if response.status_code not in estados_validos:
                    response.raise_for_status()
                time.sleep(self.delay_articulo + random.uniform(0, 0.5))
                return response
            except requests.RequestException as e:
                last_error = e
        raise RuntimeError(
            f"{metodo} falló tras {len(_RETRY_BACKOFFS)} reintentos: {url}"
        ) from last_error

    def _con_reintentos(self, metodo: str, url: str, **kwargs) -> str:
        return self._pedido(metodo, url, **kwargs).text

    def _get(self, url: str) -> str:
        return self._con_reintentos("GET", url)

    def _post(self, url: str, **kwargs) -> str:
        """POST con los mismos reintentos que `_get` (p.ej. paginación por AJAX)."""
        return self._con_reintentos("POST", url, **kwargs)

    def _get_optional(self, url: str) -> "requests.Response | None":
        """GET sin reintentos que devuelve None ante 404/error.

        Pensado para sub-sitemaps: un mes ausente no debe cortar ni demorar la
        corrida de backfill con el backoff de `_get`.
        """
        try:
            response = self._session.get(url, timeout=self.timeout)
            if response.status_code >= 400:
                return None
            time.sleep(self.delay_articulo + random.uniform(0, 0.5))
            return response
        except requests.RequestException:
            return None

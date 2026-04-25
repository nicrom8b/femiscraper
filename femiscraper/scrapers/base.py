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
    ) -> None:
        self.fecha_limite = fecha_limite
        self.delay_articulo = delay_articulo
        self.delay_pagina = delay_pagina
        self.user_agent = user_agent
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": user_agent})

    @property
    @abstractmethod
    def fuente(self) -> str:
        """ID canónico del medio — coincide con Noticia.fuente."""

    @abstractmethod
    def scrape(self) -> Iterator[RawArticle]:
        """Yield artículos uno a uno; nunca acumula en memoria."""

    def _get(self, url: str) -> str:
        last_error: Exception | None = None
        for backoff in [0, *_RETRY_BACKOFFS]:
            if backoff > 0:
                time.sleep(backoff)
            try:
                response = self._session.get(url, timeout=self.timeout)
                response.raise_for_status()
                time.sleep(self.delay_articulo + random.uniform(0, 0.5))
                return response.text
            except requests.RequestException as e:
                last_error = e
        raise RuntimeError(
            f"GET falló tras {len(_RETRY_BACKOFFS)} reintentos: {url}"
        ) from last_error

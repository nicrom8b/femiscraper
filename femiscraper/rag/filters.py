from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

CLASIFICACIONES_VALIDAS: frozenset[str] = frozenset(
    {"femicidio", "tentativa", "irrelevante", "sin_clasificar"}
)


@dataclass(frozen=True)
class RAGFilters:
    clasificacion: Sequence[str] | None = None
    fuente: Sequence[str] | None = None
    fecha_desde: date | None = None
    fecha_hasta: date | None = None

    def __post_init__(self) -> None:
        if self.fecha_desde is not None and self.fecha_hasta is not None:
            if self.fecha_desde > self.fecha_hasta:
                raise ValueError("fecha_desde no puede ser mayor que fecha_hasta")
        if self.clasificacion is not None:
            invalidas = set(self.clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(f"clasificaciones invalidas: {invalidas}")

    def to_repo_dict(self) -> dict:
        d: dict = {}
        if self.clasificacion is not None:
            d["clasificacion"] = list(self.clasificacion)
        if self.fuente is not None:
            d["fuente"] = list(self.fuente)
        if self.fecha_desde is not None:
            d["fecha_desde"] = self.fecha_desde
        if self.fecha_hasta is not None:
            d["fecha_hasta"] = self.fecha_hasta
        return d

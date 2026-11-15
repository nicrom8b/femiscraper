from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

CLASIFICACIONES_VALIDAS: frozenset[str] = frozenset(
    {"relevante", "irrelevante", "sin_clasificar"}
)
# `no_aplica` queda fuera: es el rechazo de la capa 2 (noticias irrelevantes).
TIPOS_CASO_VALIDOS: frozenset[str] = frozenset({"femicidio", "tentativa", "contexto"})


@dataclass(frozen=True)
class RAGFilters:
    clasificacion: Sequence[str] | None = None
    fuente: Sequence[str] | None = None
    fecha_desde: date | None = None
    fecha_hasta: date | None = None
    tipo_caso: Sequence[str] | None = None
    # True: solo las notas marcadas fuera de Jujuy. False: todas menos esas
    # (incluye las que están sin determinar). None: no filtra.
    fuera_de_jujuy: bool | None = None

    def __post_init__(self) -> None:
        if self.fecha_desde is not None and self.fecha_hasta is not None:
            if self.fecha_desde > self.fecha_hasta:
                raise ValueError("fecha_desde no puede ser mayor que fecha_hasta")
        if self.clasificacion is not None:
            invalidas = set(self.clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(f"clasificaciones invalidas: {invalidas}")
        if self.tipo_caso is not None:
            validar_tipo_caso(self.tipo_caso)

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
        if self.tipo_caso is not None:
            d["tipo_caso"] = list(self.tipo_caso)
        if self.fuera_de_jujuy is not None:
            d["fuera_de_jujuy"] = self.fuera_de_jujuy
        return d


def validar_tipo_caso(tipo_caso: Sequence[str]) -> None:
    invalidos = set(tipo_caso) - TIPOS_CASO_VALIDOS
    if invalidos:
        raise ValueError(
            f"tipos de caso invalidos: {invalidos} (validos: femicidio, tentativa, contexto)"
        )

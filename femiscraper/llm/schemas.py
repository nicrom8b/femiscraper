"""Schemas de salida del extractor LLM de la capa 2.

Define el contrato JSON que el modelo debe producir y que se valida antes de
persistir (spec `llm-extraction`).
"""

from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import BaseModel, Field

TipoCaso: TypeAlias = Literal["femicidio", "tentativa", "contexto"]

Vinculo: TypeAlias = Literal[
    "pareja", "ex_pareja", "familiar", "conocido", "vecino", "empleador",
    "otro", "sin_dato",
]
Modalidad: TypeAlias = Literal[
    "arma_de_fuego", "arma_blanca", "golpes", "estrangulamiento",
    "fuego_quemaduras", "asfixia", "otra", "sin_dato",
]
LugarTipo: TypeAlias = Literal[
    "vivienda", "via_publica", "lugar_de_trabajo", "descampado", "otro",
    "sin_dato",
]
EstadoJudicial: TypeAlias = Literal[
    "en_investigacion", "imputado", "procesado", "condenado", "sobreseido",
    "sin_dato",
]


class ResultadoExtraccion(BaseModel):
    tipo_caso: TipoCaso | None = None
    confianza: float = Field(ge=0.0, le=1.0)
    requiere_revision: bool = False

    victima: str | None = None
    victima_edad: int | None = None
    agresor: str | None = None
    vinculo: Vinculo | None = None
    modalidad: Modalidad | None = None
    lugar: str | None = None
    lugar_tipo: LugarTipo | None = None
    departamento: str | None = None
    municipio: str | None = None
    denuncias_previas: bool | None = None
    estado_judicial: EstadoJudicial | None = None

    victima_menor: bool | None = None
    victima_trans: bool | None = None
    victima_pueblo_orig: bool | None = None
    victima_migrante: bool | None = None
from datetime import date
from typing import Any

from pydantic import BaseModel, field_validator


class NoticiaSnippet(BaseModel):
    id: int
    titulo: str
    fuente: str
    fecha: date
    url: str
    clasificacion: str
    # Capa 2: femicidio | tentativa | contexto | no_aplica; None si no se
    # clasificó o si el modelo se abstuvo (entonces requiere_revision=True).
    tipo_caso: str | None = None
    requiere_revision: bool = False
    # True: el hecho ocurrió fuera de la provincia de Jujuy. False: en Jujuy.
    # None: sin determinar (no se trata como "fuera").
    fuera_de_jujuy: bool | None = None
    snippet: str

    @field_validator("snippet")
    @classmethod
    def truncar_snippet(cls, value: str) -> str:
        return value[:500]


class NoticiaSnippetRanked(NoticiaSnippet):
    rank: int
    distancia: float


class NoticiaCompleta(NoticiaSnippet):
    contenido: str
    departamento: str | None = None
    score_clasificacion: float | None = None
    victimas: list[dict[str, Any]] | None = None
    agresores: list[dict[str, Any]] | None = None
    lugares: list[dict[str, Any]] | None = None


class BusquedaResult(BaseModel):
    query: str
    embedder_model: str
    duracion_ms: int
    n_resultados: int
    docs: list[NoticiaSnippetRanked]


class ListaResult(BaseModel):
    total: int
    docs: list[NoticiaSnippet]


class ListaPaginadaResult(BaseModel):
    total: int  # coincidencias en la base, no las devueltas en esta página
    offset: int
    n_resultados: int
    hay_mas: bool
    docs: list[NoticiaSnippet]


class EstadisticasOut(BaseModel):
    fecha_desde: date | None = None
    fecha_hasta: date | None = None
    total: int
    # Notas relevantes según el lugar del hecho: fuera_de_jujuy, en_jujuy,
    # sin_determinar.
    por_jurisdiccion: dict[str, int] = {}
    por_clasificacion: dict[str, int]
    por_fuente: dict[str, int]
    por_departamento: dict[str, int]

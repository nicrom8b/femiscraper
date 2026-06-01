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


class EstadisticasOut(BaseModel):
    fecha_desde: date | None = None
    fecha_hasta: date | None = None
    total: int
    por_clasificacion: dict[str, int]
    por_fuente: dict[str, int]
    por_departamento: dict[str, int]

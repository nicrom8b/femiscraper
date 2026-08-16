from datetime import date

from femiscraper.mcp_server.schemas import (
    BusquedaResult,
    EstadisticasOut,
    NoticiaCompleta,
    NoticiaSnippet,
    NoticiaSnippetRanked,
)


def test_noticia_snippet_serializa_y_trunca_snippet() -> None:
    item = NoticiaSnippet(
        id=1,
        titulo="Titulo",
        fuente="pregon",
        fecha=date(2026, 5, 1),
        url="https://example.com/1",
        clasificacion="relevante",
        snippet="x" * 600,
    )

    data = item.model_dump()
    assert data["fuente"] == "pregon"
    assert data["url"] == "https://example.com/1"
    assert len(data["snippet"]) == 500


def test_noticia_snippet_ranked_hereda_y_agrega_rank_distancia() -> None:
    item = NoticiaSnippetRanked(
        id=1,
        titulo="Titulo",
        fuente="pregon",
        fecha=date(2026, 5, 1),
        url="https://example.com/1",
        clasificacion="relevante",
        snippet="texto",
        rank=1,
        distancia=0.42,
    )

    data = item.model_dump()
    assert data["rank"] == 1
    assert data["distancia"] == 0.42
    assert data["fuente"] == "pregon"
    assert data["url"] == "https://example.com/1"


def test_noticia_completa_hereda_y_agrega_contenido_jsonb() -> None:
    item = NoticiaCompleta(
        id=1,
        titulo="Titulo",
        fuente="pregon",
        fecha=date(2026, 5, 1),
        url="https://example.com/1",
        clasificacion="relevante",
        snippet="texto",
        contenido="contenido completo",
        departamento="San Pedro",
        score_clasificacion=0.9,
        victimas=[{"nombre": "A"}],
        agresores=[{"nombre": "B"}],
        lugares=[{"lugar": "C"}],
    )

    data = item.model_dump()
    assert data["contenido"] == "contenido completo"
    assert data["departamento"] == "San Pedro"
    assert data["victimas"] == [{"nombre": "A"}]
    assert data["agresores"] == [{"nombre": "B"}]
    assert data["lugares"] == [{"lugar": "C"}]


def test_busqueda_result_agrega_metadata_y_docs() -> None:
    doc = NoticiaSnippetRanked(
        id=1,
        titulo="Titulo",
        fuente="pregon",
        fecha=date(2026, 5, 1),
        url="https://example.com/1",
        clasificacion="relevante",
        snippet="texto",
        rank=1,
        distancia=0.42,
    )

    result = BusquedaResult(
        query="femicidio",
        embedder_model="test-model",
        duracion_ms=12,
        n_resultados=1,
        docs=[doc],
    )

    data = result.model_dump()
    assert data["query"] == "femicidio"
    assert data["embedder_model"] == "test-model"
    assert data["duracion_ms"] == 12
    assert data["n_resultados"] == 1
    assert data["docs"][0]["url"] == "https://example.com/1"


def test_estadisticas_out_acepta_dicts_vacios() -> None:
    result = EstadisticasOut(
        fecha_desde=None,
        fecha_hasta=None,
        total=0,
        por_clasificacion={},
        por_fuente={},
        por_departamento={},
    )

    assert result.total == 0
    assert result.por_clasificacion == {}
    assert result.por_fuente == {}
    assert result.por_departamento == {}

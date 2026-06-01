import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import server
from femiscraper.rag.retriever import RetrievalResult, RetrievedDoc


class FakeRetriever:
    def __init__(self, docs):
        self._top_k = 5
        self.docs = docs
        self.calls = []

    def retrieve(self, query, filtros=None):
        self.calls.append((query, filtros, self._top_k))
        return RetrievalResult(
            docs=[RetrievedDoc(noticia=n, distancia=0.1 + i, rank=i + 1) for i, n in enumerate(self.docs[: self._top_k])],
            query=query,
            embedder_model="fake-model",
            filtros=filtros,
            duracion_ms=3,
        )


def test_buscar_noticias_happy_path(monkeypatch, make_noticia):
    retriever = FakeRetriever([make_noticia(id=1), make_noticia(id=2)])
    monkeypatch.setattr(server.state, "retriever", retriever)

    result = asyncio.run(server.buscar_noticias("femicidio en San Pedro", top_k=2))

    assert result.n_resultados == 2
    assert result.docs[0].rank == 1
    assert result.docs[0].url
    assert result.docs[0].fuente


def test_buscar_noticias_top_k_10(monkeypatch, make_noticia):
    retriever = FakeRetriever([make_noticia(id=i) for i in range(12)])
    monkeypatch.setattr(server.state, "retriever", retriever)

    result = asyncio.run(server.buscar_noticias("query", top_k=10))

    assert result.n_resultados == 10
    assert retriever.calls[0][2] == 10


def test_buscar_noticias_sin_resultados(monkeypatch):
    monkeypatch.setattr(server.state, "retriever", FakeRetriever([]))

    result = asyncio.run(server.buscar_noticias("query"))

    assert result.n_resultados == 0
    assert result.docs == []


def test_buscar_noticias_filtros_propagados(monkeypatch, make_noticia):
    retriever = FakeRetriever([make_noticia()])
    monkeypatch.setattr(server.state, "retriever", retriever)

    asyncio.run(server.buscar_noticias("query", fuente=["pregon"]))

    assert retriever.calls[0][1].fuente == ["pregon"]


def test_buscar_noticias_fecha_desde_mayor_hasta_tool_error(monkeypatch):
    monkeypatch.setattr(server.state, "retriever", FakeRetriever([]))

    with pytest.raises(ToolError, match="fecha_desde"):
        asyncio.run(server.buscar_noticias("query", fecha_desde="2026-05-01", fecha_hasta="2026-04-01"))


def test_buscar_noticias_query_vacio_tool_error(monkeypatch):
    monkeypatch.setattr(server.state, "retriever", FakeRetriever([]))

    with pytest.raises(ToolError, match="query no puede estar vacio"):
        asyncio.run(server.buscar_noticias(""))

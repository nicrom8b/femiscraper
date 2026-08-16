import asyncio
from datetime import date

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import server
from tests.mcp_server.conftest import fake_session_factory


def test_listar_por_filtros_fuente(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def listar_por_filtros(self, **kwargs):
            return [make_noticia(fuente=kwargs["fuente"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(fuente="pregon"))

    assert result.docs[0].fuente == "pregon"


def test_listar_por_filtros_departamento(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def listar_por_filtros(self, **kwargs):
            return [make_noticia(departamento=kwargs["departamento"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(departamento="San Pedro"))

    assert result.total == 1


def test_listar_por_filtros_rango_fechas(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def listar_por_filtros(self, **kwargs):
            return [make_noticia(fecha=kwargs["fecha_desde"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(fecha_desde=date(2025, 1, 1)))

    assert result.docs[0].fecha == date(2025, 1, 1)


def test_listar_por_filtros_combinado(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def listar_por_filtros(self, **kwargs):
            return [make_noticia(fuente=kwargs["fuente"], clasificacion=kwargs["clasificacion"][0])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(fuente="pregon", clasificacion=["relevante"]))

    assert result.docs[0].fuente == "pregon"
    assert result.docs[0].clasificacion == "relevante"


def test_listar_por_filtros_clasificacion_invalida(monkeypatch):
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)

    with pytest.raises(ToolError, match="clasificaciones invalidas"):
        asyncio.run(server.listar_por_filtros(clasificacion=["inexistente"]))

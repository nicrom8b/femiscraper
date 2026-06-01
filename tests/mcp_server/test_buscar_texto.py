import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import server
from tests.mcp_server.conftest import fake_session_factory


def test_buscar_texto_encuentra_titulo(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def buscar_texto(self, termino, limit=None):
            return [make_noticia(titulo=f"Femicidio en {termino}")]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.buscar_texto("La Quiaca"))

    assert "La Quiaca" in result.docs[0].titulo


def test_buscar_texto_encuentra_contenido(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def buscar_texto(self, termino, limit=None):
            return [make_noticia(contenido=f"Av. {termino}")]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.buscar_texto("Belgrano"))

    assert result.total == 1


def test_buscar_texto_termino_vacio_tool_error(monkeypatch):
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)

    with pytest.raises(ToolError, match="termino no puede estar vacío"):
        asyncio.run(server.buscar_texto("   "))

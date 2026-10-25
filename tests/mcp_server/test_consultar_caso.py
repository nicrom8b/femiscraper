import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import server
from tests.mcp_server.conftest import fake_session_factory


def test_consultar_caso_id_existente(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def obtener_por_id(self, id):
            return make_noticia(id=id)

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.consultar_caso(847))

    assert result.id == 847
    assert result.contenido
    assert result.url
    assert result.fuente


def test_consultar_caso_id_inexistente(monkeypatch):
    class FakeRepo:
        def __init__(self, session):
            pass

        def obtener_por_id(self, id):
            return None

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    with pytest.raises(ToolError, match="noticia con id=999999 no existe"):
        asyncio.run(server.consultar_caso(999999))


def test_consultar_caso_mapea_jsonb(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def obtener_por_id(self, id):
            return make_noticia(victimas=[{"v": 1}], agresores=[{"a": 2}], lugares=[{"l": 3}])

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.consultar_caso(1))

    assert result.victimas == [{"v": 1}]
    assert result.agresores == [{"a": 2}]
    assert result.lugares == [{"l": 3}]


def test_consultar_caso_expone_tipo_caso_y_revision(monkeypatch, make_noticia):
    class FakeRepo:
        def __init__(self, session):
            pass

        def obtener_por_id(self, id):
            return make_noticia(id=id, tipo_caso=None, requiere_revision=True)

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.consultar_caso(5))

    assert result.tipo_caso is None
    assert result.requiere_revision is True

import asyncio
from datetime import date

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import server
from tests.mcp_server.conftest import fake_session_factory


class _BaseFakeRepo:
    def __init__(self, session):
        pass

    def contar_por_filtros(self, **kwargs):
        return 1


def test_listar_por_filtros_fuente(monkeypatch, make_noticia):
    class FakeRepo(_BaseFakeRepo):
        def listar_por_filtros(self, **kwargs):
            return [make_noticia(fuente=kwargs["fuente"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(fuente="pregon"))

    assert result.docs[0].fuente == "pregon"


def test_listar_por_filtros_departamento(monkeypatch, make_noticia):
    class FakeRepo(_BaseFakeRepo):
        def listar_por_filtros(self, **kwargs):
            return [make_noticia(departamento=kwargs["departamento"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(departamento="San Pedro"))

    assert result.total == 1


def test_listar_por_filtros_rango_fechas(monkeypatch, make_noticia):
    class FakeRepo(_BaseFakeRepo):
        def listar_por_filtros(self, **kwargs):
            return [make_noticia(fecha=kwargs["fecha_desde"])]

    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.listar_por_filtros(fecha_desde=date(2025, 1, 1)))

    assert result.docs[0].fecha == date(2025, 1, 1)


def test_listar_por_filtros_combinado(monkeypatch, make_noticia):
    class FakeRepo(_BaseFakeRepo):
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


class PagedFakeRepo:
    """Simula 7 coincidencias en la base y registra los kwargs de cada llamada."""

    calls: list = []

    def __init__(self, session):
        pass

    def listar_por_filtros(self, **kwargs):
        PagedFakeRepo.calls.append(("listar", kwargs))
        ids = list(range(7))[kwargs["offset"] : kwargs["offset"] + kwargs["limit"]]
        return [self.make(id=i) for i in ids]

    def contar_por_filtros(self, **kwargs):
        PagedFakeRepo.calls.append(("contar", kwargs))
        return 7


@pytest.fixture
def paged_repo(monkeypatch, make_noticia):
    PagedFakeRepo.calls = []
    PagedFakeRepo.make = staticmethod(make_noticia)
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", PagedFakeRepo)
    return PagedFakeRepo


def test_listar_total_es_el_conteo_real_no_la_pagina(paged_repo):
    result = asyncio.run(server.listar_por_filtros(limit=3))

    assert result.total == 7
    assert result.n_resultados == 3
    assert result.offset == 0
    assert result.hay_mas is True


def test_listar_ultima_pagina_hay_mas_false(paged_repo):
    result = asyncio.run(server.listar_por_filtros(limit=3, offset=6))

    assert result.n_resultados == 1
    assert result.offset == 6
    assert result.hay_mas is False


def test_listar_tipo_caso_y_offset_llegan_al_repo(paged_repo):
    asyncio.run(
        server.listar_por_filtros(tipo_caso=["femicidio"], fecha_desde=date(2022, 1, 1), offset=3)
    )

    listar = dict(paged_repo.calls)["listar"]
    contar = dict(paged_repo.calls)["contar"]
    assert listar["tipo_caso"] == ["femicidio"]
    assert listar["offset"] == 3
    # El conteo usa los mismos filtros, sin paginación.
    assert contar["tipo_caso"] == ["femicidio"]
    assert contar["fecha_desde"] == date(2022, 1, 1)
    assert "limit" not in contar and "offset" not in contar


def test_listar_docs_exponen_tipo_caso_y_snippet_corto(paged_repo, make_noticia):
    paged_repo.make = staticmethod(
        lambda **kw: make_noticia(contenido="x" * 1000, requiere_revision=True, **kw)
    )

    result = asyncio.run(server.listar_por_filtros())

    doc = result.docs[0]
    assert doc.tipo_caso == "femicidio"
    assert doc.requiere_revision is True
    assert len(doc.snippet) == server.SNIPPET_LISTADO


def test_listar_tipo_caso_invalido_tool_error(monkeypatch):
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)

    with pytest.raises(ToolError, match="tipos de caso invalidos"):
        asyncio.run(server.listar_por_filtros(tipo_caso=["no_aplica"]))


@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_listar_limit_offset_fuera_de_rango_tool_error(monkeypatch, kwargs):
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)

    with pytest.raises(ToolError, match="limit|offset"):
        asyncio.run(server.listar_por_filtros(**kwargs))


def test_listar_fuera_de_jujuy_llega_al_repo_y_al_resultado(paged_repo, make_noticia):
    paged_repo.make = staticmethod(lambda **kw: make_noticia(fuera_de_jujuy=True, **kw))
    result = asyncio.run(server.listar_por_filtros(fuera_de_jujuy=False, limit=2))

    assert dict(paged_repo.calls)["listar"]["fuera_de_jujuy"] is False
    assert dict(paged_repo.calls)["contar"]["fuera_de_jujuy"] is False
    assert result.docs[0].fuera_de_jujuy is True


def test_listar_sin_fuera_de_jujuy_no_filtra(paged_repo):
    result = asyncio.run(server.listar_por_filtros(limit=2))

    assert dict(paged_repo.calls)["listar"]["fuera_de_jujuy"] is None
    assert result.docs[0].fuera_de_jujuy is None

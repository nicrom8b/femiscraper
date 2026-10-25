"""Las descripciones de las tools son lo único que lee el agente para decidir cómo llamarlas."""

import asyncio

import pytest

from femiscraper.mcp_server import server


def _tools() -> dict:
    return {t.name: t for t in asyncio.run(server.mcp.list_tools())}


@pytest.mark.parametrize(
    "nombre",
    ["buscar_noticias", "consultar_caso", "estadisticas", "listar_por_filtros", "buscar_texto"],
)
def test_toda_tool_tiene_descripcion(nombre):
    assert len(_tools()[nombre].description or "") > 80


def test_listar_por_filtros_guia_la_enumeracion_de_casos():
    desc = _tools()["listar_por_filtros"].description

    assert "tipo_caso" in desc
    assert "hay_mas" in desc
    assert "notas, no casos" in desc


def test_buscar_noticias_menciona_el_filtro_y_deriva_a_listar():
    desc = _tools()["buscar_noticias"].description

    assert "tipo_caso" in desc
    assert "listar_por_filtros" in desc


def test_estadisticas_advierte_que_cuenta_notas():
    assert "notas, no casos" in _tools()["estadisticas"].description


def test_schema_de_listar_expone_tipo_caso_y_offset():
    props = _tools()["listar_por_filtros"].inputSchema["properties"]

    assert {"tipo_caso", "offset"} <= set(props)

"""Configuración del servidor para el acceso público: hosts, instrucciones y schema."""

import asyncio

from femiscraper.mcp_server import server


def test_hosts_permitidos():
    seguridad = server.mcp.settings.transport_security
    assert seguridad is not None
    assert seguridad.enable_dns_rebinding_protection is True
    for host in ("mcp.siempre-vivas.com", "femiscraper-mcp:8001", "localhost:8001", "127.0.0.1:8001"):
        assert host in seguridad.allowed_hosts


def test_instrucciones_de_uso_cuidado():
    texto = server.mcp.instructions.lower()
    assert "jujuy" in texto
    assert "medio" in texto and "fecha" in texto
    assert "personas" in texto
    assert "subregistro" in texto


def test_el_contexto_no_aparece_en_el_schema_de_las_tools():
    tools = asyncio.run(server.mcp.list_tools())
    assert {t.name for t in tools} == {
        "buscar_noticias",
        "consultar_caso",
        "estadisticas",
        "listar_por_filtros",
        "buscar_texto",
    }
    for tool in tools:
        assert "ctx" not in tool.inputSchema.get("properties", {}), tool.name

"""Las tools aplican el límite público y registran cada llamada.

Se llama a las tools con un `ctx` falso, igual que FastMCP: el request HTTP
(headers de Caddy) y el `clientInfo` del `initialize`.
"""

import asyncio
import time
from types import SimpleNamespace

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.mcp_server import acceso, server
from tests.mcp_server.conftest import fake_session_factory


def _ctx(publico=True, ip="200.1.2.3", cliente=("claude-code", "2.1.0"), sesion="s-1"):
    headers = {"mcp-session-id": sesion}
    if publico:
        headers.update({"x-siempre-vivas-origen": "publico", "x-forwarded-for": ip})
    info = SimpleNamespace(name=cliente[0], version=cliente[1]) if cliente else None
    return SimpleNamespace(
        request_context=SimpleNamespace(request=SimpleNamespace(headers=headers)),
        session=SimpleNamespace(client_params=SimpleNamespace(clientInfo=info)),
    )


class FakeRepo:
    def __init__(self, session):
        pass

    def buscar_texto(self, termino, limit=20):
        return []

    def obtener_por_id(self, id):
        return None


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    """Registro en memoria, límite nuevo y sal configurada en cada test."""
    filas: list[dict] = []
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server.state, "registro", filas.append)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)
    monkeypatch.setattr(acceso, "limitador", acceso.Limitador(por_minuto=10, por_hora=120))
    monkeypatch.setattr(acceso, "sal_ip", lambda: "sal-de-prueba")
    return filas


def _texto(ctx=None, termino="femicidio"):
    return asyncio.run(server.buscar_texto(termino, ctx=ctx))


def test_registra_llamada_publica(entorno):
    _texto(_ctx())

    (fila,) = entorno
    assert fila["origen"] == "publico"
    assert fila["tool"] == "buscar_texto"
    assert fila["argumentos"] == {"termino": "femicidio", "limit": 20}
    assert fila["n_resultados"] == 0
    assert fila["error"] is False
    assert fila["cliente"] == "claude-code/2.1.0"
    assert fila["sesion"] == "s-1"
    assert fila["duracion_ms"] >= 0
    assert len(fila["identidad"]) == 16
    assert "200.1.2.3" not in str(fila)


def test_registra_llamada_interna_sin_identidad(entorno):
    _texto(_ctx(publico=False))

    (fila,) = entorno
    assert fila["origen"] == "interno"
    assert fila["identidad"] is None


def test_llamada_directa_sin_ctx_es_interna(entorno):
    _texto(None)

    assert entorno[0]["origen"] == "interno"


def test_registra_errores_de_la_tool(entorno):
    with pytest.raises(ToolError):
        asyncio.run(server.consultar_caso(999, ctx=_ctx()))

    (fila,) = entorno
    assert fila["error"] is True
    assert "999" in fila["error_msg"]


def test_limite_publico_rechaza_la_llamada_11(entorno):
    for _ in range(10):
        _texto(_ctx())

    with pytest.raises(ToolError, match=r"(?i)límite.*segundos"):
        _texto(_ctx())

    assert len(entorno) == 11
    assert entorno[-1]["error"] is True
    assert entorno[-1]["error_msg"] == "limite"


def test_el_chatbot_no_tiene_limite(entorno):
    for _ in range(15):
        _texto(_ctx(publico=False))
    assert all(not f["error"] for f in entorno)


def test_otro_cliente_publico_tiene_su_cupo(entorno):
    for _ in range(10):
        _texto(_ctx(ip="1.1.1.1"))
    _texto(_ctx(ip="2.2.2.2"))
    assert entorno[-1]["error"] is False


def test_sin_sal_se_rechazan_las_publicas(entorno, monkeypatch):
    monkeypatch.setattr(acceso, "sal_ip", lambda: None)

    with pytest.raises(ToolError, match="(?i)acceso público"):
        _texto(_ctx())
    _texto(_ctx(publico=False))  # el chatbot sigue andando


def test_falla_del_registro_no_rompe_la_tool(monkeypatch):
    def romper(_fila):
        raise RuntimeError("base caída")

    monkeypatch.setattr(server.state, "registro", romper)

    result = _texto(_ctx())
    assert result.total == 0


def test_sin_registro_configurado_la_tool_anda(monkeypatch):
    monkeypatch.setattr(server.state, "registro", None)
    assert _texto(_ctx()).total == 0


# --- búsquedas semánticas públicas acotadas -----------------------------------


class RetrieverLento:
    def __init__(self):
        self.en_curso = 0
        self.maximo = 0

    def con_repo(self, repo):
        return self

    def retrieve(self, query, filtros, top_k):
        self.en_curso += 1
        self.maximo = max(self.maximo, self.en_curso)
        time.sleep(0.3)
        self.en_curso -= 1
        return SimpleNamespace(query=query, embedder_model="e5", duracion_ms=1, docs=[])


def _buscar(ctx):
    return server.buscar_noticias("femicidio", ctx=ctx)


def test_maximo_dos_busquedas_publicas_a_la_vez(monkeypatch, entorno):
    retriever = RetrieverLento()
    monkeypatch.setattr(server.state, "retriever", retriever)

    async def escenario():
        await asyncio.gather(*(_buscar(_ctx(ip=f"9.9.9.{i}")) for i in range(4)))

    asyncio.run(escenario())
    assert retriever.maximo == 2
    assert len(entorno) == 4


def test_busqueda_publica_ocupada_falla_tras_la_espera(monkeypatch, entorno):
    retriever = RetrieverLento()
    monkeypatch.setattr(server.state, "retriever", retriever)
    monkeypatch.setattr(acceso, "ESPERA_BUSQUEDA_S", 0.05)

    async def escenario():
        return await asyncio.gather(
            *(_buscar(_ctx(ip=f"9.9.9.{i}")) for i in range(3)), return_exceptions=True
        )

    resultados = asyncio.run(escenario())
    errores = [r for r in resultados if isinstance(r, ToolError)]
    assert len(errores) == 1
    assert "ocupado" in str(errores[0]).lower()


def test_el_chatbot_no_espera_a_las_publicas(monkeypatch, entorno):
    retriever = RetrieverLento()
    monkeypatch.setattr(server.state, "retriever", retriever)
    monkeypatch.setattr(acceso, "ESPERA_BUSQUEDA_S", 0.05)

    async def escenario():
        return await asyncio.gather(
            *(_buscar(_ctx(ip=f"9.9.9.{i}")) for i in range(2)),
            _buscar(_ctx(publico=False)),
            return_exceptions=True,
        )

    resultados = asyncio.run(escenario())
    assert not any(isinstance(r, Exception) for r in resultados)
    assert retriever.maximo == 3

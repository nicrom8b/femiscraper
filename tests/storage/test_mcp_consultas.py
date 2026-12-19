"""Registro de consultas al MCP (`mcp_consultas`): guardar, purgar y resumir."""

import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, select

from femiscraper.storage.models import McpConsulta
from femiscraper.storage.repository import ConsultaMcpRepository

# El CLI hace commit: las filas de estos tests se marcan con este cliente y se
# borran a mano.
_CLIENTE = "pytest-mcp-consultas"


@pytest.fixture(autouse=True)
def limpiar(db_session):
    yield
    db_session.rollback()
    db_session.execute(delete(McpConsulta).where(McpConsulta.cliente == _CLIENTE))
    db_session.commit()


def _fila(**campos):
    fila = {
        "origen": "publico",
        "tool": "buscar_noticias",
        "argumentos": {"query": "femicidios 2020", "top_k": 5},
        "n_resultados": 5,
        "duracion_ms": 120,
        "error": False,
        "error_msg": None,
        "cliente": _CLIENTE,
        "sesion": "s-1",
        "identidad": "0123456789abcdef",
    }
    fila.update(campos)
    return fila


def _contar(db_session):
    return db_session.scalar(
        select(func.count()).select_from(McpConsulta).where(McpConsulta.cliente == _CLIENTE)
    )


def test_guardar_una_consulta(db_session):
    ConsultaMcpRepository(db_session).guardar(_fila())
    db_session.commit()

    fila = db_session.scalars(select(McpConsulta).where(McpConsulta.cliente == _CLIENTE)).one()
    assert fila.origen == "publico"
    assert fila.argumentos == {"query": "femicidios 2020", "top_k": 5}
    assert fila.creado_en is not None


def test_origen_invalido_se_rechaza(db_session):
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        ConsultaMcpRepository(db_session).guardar(_fila(origen="otro"))
        db_session.flush()


def test_purgar_borra_solo_lo_viejo(db_session):
    repo = ConsultaMcpRepository(db_session)
    repo.guardar(_fila(creado_en=datetime.now(timezone.utc) - timedelta(days=200)))
    repo.guardar(_fila())
    db_session.commit()

    borradas = repo.purgar(antes_de=datetime.now(timezone.utc) - timedelta(days=180))
    db_session.commit()

    assert borradas >= 1
    assert _contar(db_session) == 1


def test_resumen_por_dia_origen_y_tool(db_session):
    repo = ConsultaMcpRepository(db_session)
    repo.guardar(_fila())
    repo.guardar(_fila(identidad="ffffffffffffffff"))
    repo.guardar(_fila(error=True, error_msg="limite"))
    repo.guardar(_fila(origen="interno", identidad=None, tool="buscar_texto"))
    db_session.commit()

    filas = [
        f
        for f in repo.resumen(desde=datetime.now(timezone.utc) - timedelta(days=1))
        if f.tool in ("buscar_noticias", "buscar_texto")
    ]
    publico = next(f for f in filas if f.origen == "publico" and f.tool == "buscar_noticias")
    assert publico.llamadas >= 3
    assert publico.clientes >= 2
    assert publico.rechazos_limite >= 1
    assert any(f.origen == "interno" and f.tool == "buscar_texto" for f in filas)


# --- CLI -----------------------------------------------------------------------


def _run(*args):
    return subprocess.run(
        [sys.executable, "-m", "femiscraper.main", *args], capture_output=True, text=True
    )


def test_cli_resumen(db_session):
    ConsultaMcpRepository(db_session).guardar(_fila())
    db_session.commit()

    res = _run("mcp-consultas", "--dias", "7")

    assert res.returncode == 0, res.stderr
    assert "buscar_noticias" in res.stdout
    assert "publico" in res.stdout


def test_cli_purgar(db_session):
    ConsultaMcpRepository(db_session).guardar(
        _fila(creado_en=datetime.now(timezone.utc) - timedelta(days=400))
    )
    db_session.commit()

    res = _run("mcp-purgar-consultas")

    assert res.returncode == 0, res.stderr
    assert _contar(db_session) == 0

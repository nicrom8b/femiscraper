"""Guard: el MCP se publica solo por Caddy, marcado como público.

El servidor no tiene autenticación: el límite de uso y el registro dependen de
que todo el tráfico público entre por Caddy con el header
`X-Siempre-Vivas-Origen: publico`. Si el puerto del host se abriera a todas las
interfaces, se podría llegar al MCP sin el header y sin límite.
"""

from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load((RAIZ / "docker-compose.yml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def mcp(compose) -> dict:
    return compose["services"]["femiscraper-mcp"]


def test_puerto_del_host_solo_local(mcp):
    assert mcp["ports"] == ["127.0.0.1:8001:8001"]


def test_red_de_caddy(mcp, compose):
    assert "caddy_edge" in mcp["networks"]
    assert compose["networks"]["caddy_edge"]["external"] is True


def test_labels_de_caddy(mcp):
    labels = mcp["labels"]
    assert labels["caddy"] == "mcp.siempre-vivas.com"
    assert labels["caddy.reverse_proxy"] == "{{upstreams 8001}}"
    assert labels["caddy.reverse_proxy.flush_interval"] == "-1"
    assert labels["caddy.reverse_proxy.header_up"] == "X-Siempre-Vivas-Origen publico"


def test_crontab_purga_las_consultas_a_diario():
    lineas = [
        linea
        for linea in (RAIZ / "scripts" / "crontab").read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.lstrip().startswith("#")
    ]
    purgas = [linea for linea in lineas if "mcp-purgar-consultas" in linea]
    assert len(purgas) == 1
    minuto, hora, dia, mes, semana = purgas[0].split()[:5]
    assert (dia, mes, semana) == ("*", "*", "*")
    assert minuto.isdigit() and hora.isdigit()

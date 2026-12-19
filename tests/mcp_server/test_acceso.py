"""Acceso público al MCP: origen, identidad seudonimizada y límite de uso."""

from datetime import date

import pytest

from femiscraper.config import settings
from femiscraper.mcp_server import acceso


# --- origen e identidad ------------------------------------------------------


def test_origen_publico_con_header_de_caddy():
    origen, ip = acceso.origen_de(
        {"x-siempre-vivas-origen": "publico", "x-forwarded-for": "200.1.2.3, 10.0.0.1"}
    )
    assert origen == "publico"
    assert ip == "200.1.2.3"


def test_origen_interno_sin_header():
    assert acceso.origen_de({"x-forwarded-for": "200.1.2.3"}) == ("interno", None)


def test_origen_interno_sin_headers():
    assert acceso.origen_de(None) == ("interno", None)


def test_publico_sin_ip_usa_desconocida():
    assert acceso.origen_de({"x-siempre-vivas-origen": "publico"}) == ("publico", "desconocida")


def test_seudonimo_estable_en_el_dia():
    a = acceso.seudonimo("200.1.2.3", date(2026, 12, 19), "sal")
    b = acceso.seudonimo("200.1.2.3", date(2026, 12, 19), "sal")
    assert a == b
    assert len(a) == 16
    assert "200" not in a


def test_seudonimo_cambia_de_dia_y_de_sal():
    hoy = acceso.seudonimo("200.1.2.3", date(2026, 12, 19), "sal")
    assert acceso.seudonimo("200.1.2.3", date(2026, 12, 20), "sal") != hoy
    assert acceso.seudonimo("200.1.2.3", date(2026, 12, 19), "otra") != hoy


# --- límite ------------------------------------------------------------------


def test_limite_por_minuto():
    lim = acceso.Limitador(por_minuto=10, por_hora=120)
    for i in range(10):
        assert lim.registrar("c1", ahora=1000.0 + i) is None
    espera = lim.registrar("c1", ahora=1009.5)
    assert espera is not None and 0 < espera <= 60


def test_limite_se_libera_al_pasar_el_minuto():
    lim = acceso.Limitador(por_minuto=2, por_hora=120)
    lim.registrar("c1", ahora=0.0)
    lim.registrar("c1", ahora=1.0)
    assert lim.registrar("c1", ahora=30.0) is not None
    assert lim.registrar("c1", ahora=61.0) is None


def test_limite_por_hora():
    lim = acceso.Limitador(por_minuto=1000, por_hora=3)
    for t in (0.0, 100.0, 200.0):
        assert lim.registrar("c1", ahora=t) is None
    espera = lim.registrar("c1", ahora=300.0)
    assert espera == pytest.approx(3300.0)


def test_limite_es_por_cliente():
    lim = acceso.Limitador(por_minuto=1, por_hora=10)
    assert lim.registrar("c1", ahora=0.0) is None
    assert lim.registrar("c2", ahora=0.0) is None
    assert lim.registrar("c1", ahora=1.0) is not None


def test_rechazo_no_consume_cupo():
    lim = acceso.Limitador(por_minuto=1, por_hora=10)
    lim.registrar("c1", ahora=0.0)
    for t in range(1, 50):
        lim.registrar("c1", ahora=float(t))
    assert lim.registrar("c1", ahora=60.5) is None


# --- argumentos para el registro ----------------------------------------------


def test_recorta_argumentos_largos():
    args = acceso.recortar({"query": "x" * 1000, "top_k": 5, "fuente": ["a" * 400]})
    assert len(args["query"]) <= 301
    assert args["top_k"] == 5
    assert len(args["fuente"][0]) <= 301


def test_recorta_serializa_fechas():
    assert acceso.recortar({"fecha_desde": date(2020, 1, 1)}) == {"fecha_desde": "2020-01-01"}


def test_defaults_dejan_pasar_una_pregunta_completa():
    """La respuesta más larga del chatbot en producción usó 28 llamadas al MCP."""
    lim = acceso.Limitador(settings.MCP_LIMITE_POR_MINUTO, settings.MCP_LIMITE_POR_HORA)
    assert all(lim.registrar("c1", ahora=float(i)) is None for i in range(28))
    assert (settings.MCP_LIMITE_POR_MINUTO, settings.MCP_LIMITE_POR_HORA) == (60, 300)

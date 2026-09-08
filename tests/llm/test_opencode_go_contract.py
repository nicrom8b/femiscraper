"""Guard: lo que el proveedor OpenCode Go exige del cliente en tiempo de ejecución.

Dos requisitos que no son del código de femiscraper sino del entorno en el que
corre, y que rompieron producción sin que se notara.

**1. El header `x-opencode-session`.** Desde el 2026-09-07 OpenCode Go rechaza con
HTTP 400 las requests que no lo traen:

    Error from provider (Console Go): Request is missing x-opencode-session y
    cannot be routed efficiently.

El chatbot Siempre Vivas ya lo había absorbido ese mismo día (`my_agent/agent.py`);
femiscraper no, y la capa 2 quedó tirando el 100% de las llamadas desde entonces.
El session se regenera por request, igual que en el chatbot: con un session fijo el
proveedor cachea el prompt.

**2. `tenacity` instalado.** LiteLLM lo importa sólo cuando tiene que **reintentar**
(`num_retries`). Si falta, cualquier error del proveedor se convierte en

    Fallo la llamada al LLM: tenacity import failed... No module named 'tenacity'

que **oculta la causa real**. Estaba en el `.venv` del host por una dependencia de
desarrollo y ausente en la imagen, que instala con `--no-dev`: el mismo patrón
dev/prod del postmortem del scheduler. Por eso el error de arriba tardó dos días en
diagnosticarse.

Ver `docs/postmortem-scheduler-crond.md` y `docs/capa2-llm.md`.
"""

import tomllib
from pathlib import Path

import pytest

from femiscraper.llm.extractor import ExtractorLLM

RAIZ = Path(__file__).resolve().parents[2]


class _RespuestaFalsa:
    def __init__(self, content: str) -> None:
        self.choices = [
            type("_C", (), {"message": type("_M", (), {"content": content})()})()
        ]


@pytest.fixture
def capturar_kwargs(monkeypatch):
    """Intercepta litellm.completion y guarda los kwargs de cada llamada."""
    llamadas: list[dict] = []

    def fake_completion(**kwargs):
        llamadas.append(kwargs)
        return _RespuestaFalsa('{"tipo_caso": "no_aplica", "confianza": 0.9}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    return llamadas


def test_manda_el_header_de_sesion_que_exige_opencode_go(capturar_kwargs):
    ExtractorLLM(api_key="sk-test").extraer("t", "c")

    headers = capturar_kwargs[0].get("extra_headers") or {}
    assert "x-opencode-session" in headers, (
        "Sin `x-opencode-session` OpenCode Go rechaza la request con HTTP 400 "
        f"(MissingSessionID). Headers enviados: {headers!r}"
    )
    assert headers["x-opencode-session"], "El session id no puede ir vacío"


def test_manda_un_user_agent_propio(capturar_kwargs):
    """El proveedor pide un UA del cliente, no el genérico del SDK."""
    ExtractorLLM(api_key="sk-test").extraer("t", "c")

    headers = capturar_kwargs[0].get("extra_headers") or {}
    ua = headers.get("User-Agent", "")
    assert "femiscraper" in ua.lower(), (
        f"Se espera un User-Agent propio del proyecto. Enviado: {ua!r}"
    )


def test_el_session_se_regenera_en_cada_request(capturar_kwargs):
    """Con un session fijo el proveedor cachea el prompt (igual que en el chatbot)."""
    extractor = ExtractorLLM(api_key="sk-test")
    extractor.extraer("t1", "c1")
    extractor.extraer("t2", "c2")

    sesiones = [k["extra_headers"]["x-opencode-session"] for k in capturar_kwargs]
    assert len(set(sesiones)) == 2, (
        f"El x-opencode-session debe cambiar por request; se repitió: {sesiones!r}"
    )


def test_tenacity_es_dependencia_declarada_del_extra_llm():
    """Sin tenacity, el reintento de LiteLLM enmascara el error real del proveedor."""
    pyproject = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    extra_llm = pyproject["project"]["optional-dependencies"]["llm"]
    paquetes = {d.split(">=")[0].split("==")[0].split("[")[0].strip() for d in extra_llm}
    assert "tenacity" in paquetes, (
        "El extra `llm` tiene que declarar tenacity. LiteLLM lo importa al reintentar "
        "y la imagen instala con --no-dev, asi que sin declararlo cualquier error del "
        f"proveedor se reporta como 'No module named tenacity'. Extra actual: {extra_llm}"
    )


def test_tenacity_se_puede_importar_en_este_entorno():
    pytest.importorskip("tenacity")

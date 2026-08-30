import pytest
from pydantic import ValidationError

from femiscraper.llm.schemas import ResultadoExtraccion


def test_json_valido_se_valida():
    r = ResultadoExtraccion.model_validate({
        "tipo_caso": "femicidio",
        "confianza": 0.95,
        "requiere_revision": False,
        "victima": "María García",
        "victima_edad": 42,
        "agresor": "Juan Pérez",
        "vinculo": "ex_pareja",
        "modalidad": "golpes",
    })
    assert r.tipo_caso == "femicidio"
    assert r.victima == "María García"
    assert r.vinculo == "ex_pareja"


def test_tipo_caso_fuera_del_enum_rechazado():
    with pytest.raises(ValidationError):
        ResultadoExtraccion.model_validate({
            "tipo_caso": "invalido",
            "confianza": 0.9,
        })


def test_confianza_fuera_de_rango_rechazada():
    with pytest.raises(ValidationError):
        ResultadoExtraccion.model_validate({
            "tipo_caso": "contexto",
            "confianza": 1.5,
        })


def test_resultado_vacio_por_defecto():
    r = ResultadoExtraccion(confianza=0.5)
    assert r.tipo_caso is None
    assert r.requiere_revision is False
    assert r.victima is None

def test_no_aplica_es_tipo_caso_valido():
    """Rechazo explícito: la noticia no es un caso de violencia de género.

    Distinto de `None`, que significa duda del modelo.
    """
    r = ResultadoExtraccion.model_validate({
        "tipo_caso": "no_aplica",
        "confianza": 0.95,
        "requiere_revision": False,
    })
    assert r.tipo_caso == "no_aplica"
    assert r.requiere_revision is False

from datetime import date

import pytest

from femiscraper.rag.filters import RAGFilters


def test_fecha_desde_mayor_que_hasta_lanza_error():
    with pytest.raises(ValueError, match="fecha_desde"):
        RAGFilters(fecha_desde=date(2026, 5, 1), fecha_hasta=date(2026, 4, 1))


def test_clasificacion_invalida_lanza_error():
    with pytest.raises(ValueError, match="clasificaciones invalidas"):
        RAGFilters(clasificacion=["relevante", "foo"])


def test_clasificaciones_validas_no_lanza_error():
    f = RAGFilters(clasificacion=["relevante", "irrelevante"])
    assert list(f.clasificacion) == ["relevante", "irrelevante"]


def test_to_repo_dict_con_valores():
    f = RAGFilters(fuente=["todojujuy"], fecha_desde=date(2025, 1, 1))
    assert f.to_repo_dict() == {"fuente": ["todojujuy"], "fecha_desde": date(2025, 1, 1)}


def test_to_repo_dict_vacio():
    assert RAGFilters().to_repo_dict() == {}


def test_ragfilters_es_frozen():
    f = RAGFilters(fuente=["pregon"])
    with pytest.raises(Exception):
        f.fuente = ["otro"]


def test_tipo_caso_invalido_lanza_error():
    with pytest.raises(ValueError, match="tipos de caso invalidos"):
        RAGFilters(tipo_caso=["femicidio", "no_aplica"])


def test_to_repo_dict_incluye_tipo_caso():
    f = RAGFilters(tipo_caso=["femicidio", "tentativa"])
    assert f.to_repo_dict() == {"tipo_caso": ["femicidio", "tentativa"]}


def test_to_repo_dict_incluye_fuera_de_jujuy_solo_si_se_pide():
    assert RAGFilters(fuera_de_jujuy=False).to_repo_dict() == {"fuera_de_jujuy": False}
    assert RAGFilters(fuera_de_jujuy=True).to_repo_dict() == {"fuera_de_jujuy": True}
    assert "fuera_de_jujuy" not in RAGFilters().to_repo_dict()

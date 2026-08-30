from femiscraper.llm.evaluacion import (
    evaluar_clasificacion,
    evaluar_ufem,
)


def _doradas_y_predicciones():
    doradas = [
        {"id": 1, "titulo": "t", "contenido": "c", "tipo_caso": "femicidio"},
        {"id": 2, "titulo": "t", "contenido": "c", "tipo_caso": "femicidio"},
        {"id": 3, "titulo": "t", "contenido": "c", "tipo_caso": "tentativa"},
        {"id": 4, "titulo": "t", "contenido": "c", "tipo_caso": "contexto"},
    ]
    predicciones = [
        {"tipo_caso": "femicidio", "confianza": 0.9},
        {"tipo_caso": "tentativa", "confianza": 0.8},
        {"tipo_caso": "tentativa", "confianza": 0.7},
        {"tipo_caso": "contexto", "confianza": 0.6},
    ]
    return doradas, predicciones


def test_evaluar_clasificacion_reporta_metricas():
    doradas, preds = _doradas_y_predicciones()
    res = evaluar_clasificacion(doradas, preds)
    assert 0.0 <= res["cobertura"] <= 1.0
    assert res["f1_macro"] > 0
    assert len(res["matriz_confusion"]) == 3
    assert all(len(fila) == 3 for fila in res["matriz_confusion"])
    assert set(res["clases"]) == {"femicidio", "tentativa", "contexto"}


def test_cobertura_y_abstencion():
    doradas, preds = _doradas_y_predicciones()
    res = evaluar_clasificacion(doradas, preds, umbral=0.0)
    assert res["n"] == 4
    assert res["n_abstenciones"] == 0
    assert res["cobertura"] == 1.0


def test_abstencion_baja_cobertura_y_f1_se_calcula_sobre_no_abst():
    doradas, preds = _doradas_y_predicciones()
    # umbral 0.95 abstiene todo
    res = evaluar_clasificacion(doradas, preds, umbral=0.95)
    assert res["cobertura"] == 0.0
    assert res["n_abstenciones"] == 4


def test_evaluar_ufem_empareja_texto():
    muestra = [
        {"victima_esperada": "María García", "victima_predicha": "María García",
         "agresor_esperado": "Juan", "agresor_predicho": "Pedro"},
        {"victima_esperada": None, "victima_predicha": None,
         "agresor_esperado": None, "agresor_predicho": None},
    ]
    res = evaluar_ufem(muestra)
    assert res[0]["victima_match"] is True
    assert res[0]["agresor_match"] is False
    assert res[1]["victima_match"] is True
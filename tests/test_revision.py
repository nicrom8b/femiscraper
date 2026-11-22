import csv
from types import SimpleNamespace

import pytest

from femiscraper.revision import clopper_pearson, exportar_correcciones, indicadores


def _rev(id, noticia_id, accion, origen, anterior="no_aplica", nuevo="no_aplica", semilla=None):
    return SimpleNamespace(
        id=id, noticia_id=noticia_id, accion=accion, origen=origen, semilla=semilla,
        tipo_caso_anterior=anterior, tipo_caso_nuevo=nuevo,
    )


def test_clopper_pearson_coincide_con_el_informe():
    lo, hi = clopper_pearson(2, 30)
    assert round(lo, 4) == 0.0082
    assert round(hi, 4) == 0.2207


def test_clopper_pearson_bordes():
    assert clopper_pearson(0, 10)[0] == 0.0
    assert clopper_pearson(10, 10)[1] == 1.0
    assert clopper_pearson(0, 0) == (None, None)


def test_tasa_solo_con_la_muestra_aleatoria():
    revs = [_rev(i, i, "confirmar", "muestra_aleatoria", semilla=1) for i in range(28)]
    revs += [_rev(100 + i, 100 + i, "corregir", "muestra_aleatoria", nuevo="contexto", semilla=1) for i in range(2)]
    revs += [_rev(200 + i, 200 + i, "corregir", "cola_priorizada", nuevo="femicidio") for i in range(10)]

    ind = indicadores(revs, dudas=246, relevantes=2519)

    assert ind["dudas"] == {"dudas": 246, "relevantes": 2519, "proporcion": pytest.approx(246 / 2519)}
    m = ind["rechazos"]["muestra_aleatoria"]
    assert (m["revisados"], m["devueltos"], m["confirmados"]) == (30, 2, 28)
    assert m["tasa_erroneos"] == pytest.approx(2 / 30)
    assert round(m["ic95"][0], 4) == 0.0082
    c = ind["rechazos"]["cola_priorizada"]
    assert (c["revisados"], c["devueltos"]) == (10, 10)


def test_cuenta_la_ultima_revision_de_cada_nota():
    revs = [
        _rev(1, 5, "confirmar", "muestra_aleatoria", semilla=1),
        _rev(2, 5, "corregir", "muestra_aleatoria", nuevo="contexto", semilla=1),
    ]
    m = indicadores(revs, dudas=0, relevantes=0)["rechazos"]["muestra_aleatoria"]
    assert (m["revisados"], m["devueltos"]) == (1, 1)


def test_matriz_anterior_por_nuevo():
    revs = [
        _rev(1, 1, "corregir", "puntual", anterior=None, nuevo="tentativa"),
        _rev(2, 2, "corregir", "puntual", anterior="femicidio", nuevo="contexto"),
        _rev(3, 3, "corregir", "puntual", anterior="femicidio", nuevo="contexto"),
    ]
    matriz = indicadores(revs, dudas=0, relevantes=0)["matriz"]
    assert matriz[("sin_tipo", "tentativa")] == 1
    assert matriz[("femicidio", "contexto")] == 2


def test_exportar_formato_del_set_dorado(tmp_path):
    filas = [
        SimpleNamespace(id=1076, fuente="todojujuy", fecha="2025-10-28", url="u", titulo="t",
                        contenido="c", tipo_caso="contexto", nota="caso María Cash"),
    ]
    salida = tmp_path / "correcciones.csv"

    exportar_correcciones(filas, salida)

    with open(salida, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0].keys()) == ["id", "fuente", "fecha", "url", "titulo", "contenido", "tipo_caso", "notas"]
    assert rows[0]["tipo_caso"] == "contexto" and rows[0]["notas"] == "caso María Cash"


def test_exportar_se_niega_a_pisar_las_73(tmp_path, monkeypatch):
    dorado = tmp_path / "dataset_tipo_caso.csv"
    dorado.write_text("original")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError, match="congelad"):
        exportar_correcciones([], "dataset_tipo_caso.csv")
    with pytest.raises(ValueError, match="congelad"):
        exportar_correcciones([], dorado)

    assert dorado.read_text() == "original"

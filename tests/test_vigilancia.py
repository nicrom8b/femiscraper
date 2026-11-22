from datetime import date, timedelta

from femiscraper.vigilancia import avisos_fuentes, umbral_fuente

HOY = date(2026, 11, 22)


def _dias(*offsets):
    return [HOY - timedelta(days=o) for o in offsets]


def test_umbral_minimo_para_medio_que_publica_todos_los_dias():
    assert umbral_fuente(_dias(*range(1, 60)), minimo=4) == 4


def test_umbral_es_el_doble_del_p90_de_los_huecos():
    # huecos de 13 días, como portaldelnorte
    dias = _dias(*range(1, 200, 13))
    assert umbral_fuente(dias, minimo=4, hoy=HOY) == 26


def test_con_pocos_huecos_usa_el_minimo():
    assert umbral_fuente(_dias(1, 30, 60), minimo=4) == 4


def _avisos(dias_por_fuente, errores=None, fuentes=None):
    return avisos_fuentes(
        fuentes or list(dias_por_fuente),
        dias_por_fuente,
        errores or {},
        hoy=HOY,
        minimo=4,
    )


def test_medio_caido_avisa_con_umbral():
    # publicaba todos los días hasta hace 16
    avisos = _avisos({"pregon": _dias(*range(16, 90))})
    assert avisos == ["pregon: sin notas nuevas desde 2026-11-06 (16 días; umbral 4)"]


def test_medio_al_dia_no_avisa():
    assert _avisos({"eltribuno": _dias(*range(1, 90))}) == []


def test_medio_chico_con_huecos_normales_largos_no_avisa():
    # huecos de 13 días; lleva 15 sin notas, umbral 26
    dias = _dias(*range(15, 200, 13))
    assert _avisos({"portaldelnorte": dias}) == []


def test_medio_sin_ninguna_nota_avisa():
    assert _avisos({}, fuentes=["nuevo"]) == ["nuevo: sin notas guardadas en los últimos 90 días"]


def test_scraper_con_error_avisa_primero():
    avisos = _avisos(
        {"quepasajujuy": _dias(*range(1, 90))},
        errores={"quepasajujuy": "RuntimeError: GET falló"},
    )
    assert avisos == ["quepasajujuy: el scraper falló (RuntimeError: GET falló)"]

from datetime import date

from femiscraper.pipeline.normalizer import normalize_date

LIMITE = date(2025, 1, 1)


def test_fecha_valida_retornada():
    d = date(2025, 3, 15)
    assert normalize_date(d, LIMITE) == d


def test_fecha_igual_al_limite_retornada():
    assert normalize_date(LIMITE, LIMITE) == LIMITE


def test_fecha_anterior_descartada():
    assert normalize_date(date(2024, 12, 31), LIMITE) is None


def test_fecha_none_descartada():
    assert normalize_date(None, LIMITE) is None

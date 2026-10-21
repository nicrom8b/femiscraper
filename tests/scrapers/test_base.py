from datetime import date

from femiscraper.pipeline.normalizer import normalize_date
from femiscraper.scrapers.base import BaseScraper


class _DummyScraper(BaseScraper):
    @property
    def fuente(self) -> str:
        return "dummy"

    def scrape(self, repo=None):
        return iter([])


def test_piso_usa_fecha_limite_sin_ventana():
    scraper = _DummyScraper(fecha_limite=date(2025, 1, 1))
    assert scraper.fecha_desde is None
    assert scraper.fecha_hasta is None
    assert scraper.piso == date(2025, 1, 1)


def test_piso_usa_fecha_desde_con_ventana():
    scraper = _DummyScraper(fecha_limite=date(2025, 1, 1), fecha_desde=date(2021, 1, 1))
    assert scraper.piso == date(2021, 1, 1)
    assert scraper.fecha_limite == date(2025, 1, 1)


def test_acepta_fecha_hasta():
    scraper = _DummyScraper(fecha_limite=date(2025, 1, 1), fecha_hasta=date(2021, 12, 31))
    assert scraper.fecha_hasta == date(2021, 12, 31)
    assert scraper.piso == date(2025, 1, 1)


def test_normalize_date_respeta_piso_de_ventana():
    assert normalize_date(date(2020, 12, 31), date(2021, 1, 1)) is None
    assert normalize_date(date(2021, 6, 1), date(2021, 1, 1)) == date(2021, 6, 1)


def test_normalize_date_respeta_techo_de_ventana():
    assert normalize_date(date(2022, 1, 1), date(2021, 1, 1), date(2021, 12, 31)) is None
    assert normalize_date(date(2021, 6, 1), date(2021, 1, 1), date(2021, 12, 31)) == date(2021, 6, 1)


def test_normalize_date_sin_techo_mantiene_comportamiento():
    assert normalize_date(date(2030, 1, 1), date(2021, 1, 1)) == date(2030, 1, 1)

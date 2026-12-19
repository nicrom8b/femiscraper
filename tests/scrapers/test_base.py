from datetime import date

import responses as responses_lib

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


@responses_lib.activate
def test_pedido_devuelve_respuesta_sin_seguir_redireccion():
    url = "https://example.com/-n1"
    responses_lib.add(
        responses_lib.HEAD, url, status=301, headers={"Location": "/tag/nota-n1"}
    )
    scraper = _DummyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0)
    resp = scraper._pedido("HEAD", url, allow_redirects=False)
    assert resp.status_code == 301
    assert resp.headers["Location"] == "/tag/nota-n1"

from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
import responses as responses_lib

from femiscraper.scrapers.elsubmarino import ElSubmarinoScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "elsubmarino"

_ARTICLE_URL = "https://elsubmarinojujuy.com.ar/un-policial-negro-se-estrena-en-el-espacio-incca/"


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return ElSubmarinoScraper(fecha_limite=date(2018, 1, 1))


def test_links_listado(scraper, listado_html):
    items = scraper._links_y_fechas_listado(listado_html)
    assert len(items) > 0
    for url, fecha in items:
        assert url.startswith("https://elsubmarinojujuy.com.ar/")
        assert fecha is None or isinstance(fecha, date)


def test_fecha_listado_espanol(scraper, listado_html):
    items = scraper._links_y_fechas_listado(listado_html)
    fechas = [f for _, f in items if f is not None]
    assert len(fechas) > 0
    for f in fechas:
        assert isinstance(f, date)


def test_parsear_articulo(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html, date(2019, 8, 25))
    assert art.url == _ARTICLE_URL
    assert art.titulo
    assert art.contenido
    assert "<" in art.contenido_crudo
    assert art.fecha == date(2019, 8, 25)
    assert art.fuente == "elsubmarino"


def test_stop_en_fecha_limite(listado_html, articulo_html):
    scraper = ElSubmarinoScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    with patch.object(scraper._session, "get") as mock_get:
        import requests as req

        class FakeResp:
            def __init__(self, status_code, text):
                self.status_code = status_code
                self.text = text

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise req.HTTPError(response=self)

        mock_get.side_effect = [FakeResp(200, listado_html), FakeResp(404, "")]
        results = list(scraper.scrape())

    # Las fechas del listado (2018-2019) son < fecha_limite (2025-01-01) → stop inmediato
    assert results == []


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    listado_minimal = f"""
    <html><body>
      <div class="post-listing">
        <article class="item-list">
          <h2 class="post-box-title"><a href="{_ARTICLE_URL}">Un policial negro</a></h2>
          <span class="tie-date">sábado, 25 agosto, 2018</span>
        </article>
      </div>
    </body></html>
    """
    _BASE = "https://elsubmarinojujuy.com.ar/tag/"
    responses_lib.add(responses_lib.GET, f"{_BASE}femicidio/", body=listado_minimal, status=200)
    responses_lib.add(responses_lib.GET, f"{_BASE}femicidio/page/2/", body="<html></html>", status=404)
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)
    responses_lib.add(responses_lib.GET, f"{_BASE}violencia-de-genero/", body="<html></html>", status=404)

    repo = NoticiaRepository(db_session)
    scraper = ElSubmarinoScraper(
        fecha_limite=date(2018, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

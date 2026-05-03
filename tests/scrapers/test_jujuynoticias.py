import inspect
import re
from datetime import date
from pathlib import Path

import pytest
import responses as responses_lib
from bs4 import BeautifulSoup

from femiscraper.scrapers.jujuynoticias import API_URL, JujuyNoticiasScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "jujuynoticias"

_ARTICLE_URL = "https://www.jujuynoticias.com.ar/2025/08/13/agua-potable-de-jujuy-desmiente-categoricamente-publicaciones-falsas-en-redes-sociales/"
_ARTICLE_DATE = date(2025, 8, 13)


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return JujuyNoticiasScraper(fecha_limite=date(2025, 1, 1))


def test_parsear_listado_extrae_urls_y_fechas():
    html = FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select("div.vw-post-box a.vw-post-box__link")
    assert len(links) >= 1
    _RE_DATE = re.compile(r"/(\d{4})/(\d{2})/(\d{2})/")
    for link in links:
        url = link["href"]
        m = _RE_DATE.search(url)
        assert m is not None, f"URL sin fecha: {url}"
        fecha = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        assert isinstance(fecha, date)


def test_parsear_articulo_produce_raw_article(scraper, articulo_html):
    art = scraper._parsear_articulo_desde_html(_ARTICLE_URL, _ARTICLE_DATE, articulo_html)
    assert art.url == _ARTICLE_URL
    assert art.titulo
    assert art.contenido
    assert art.contenido_crudo
    assert art.fecha == _ARTICLE_DATE
    assert art.fuente == "jujuynoticias"


def test_scrape_es_generator():
    assert inspect.isgeneratorfunction(JujuyNoticiasScraper.scrape)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    api_page1 = [{"link": _ARTICLE_URL, "date": "2025-08-13T10:00:00"}]
    api_page2 = []

    import json
    responses_lib.add(
        responses_lib.GET, API_URL,
        body=json.dumps(api_page1), status=200,
        content_type="application/json",
        headers={"X-WP-TotalPages": "2", "X-WP-Total": "1"},
    )
    responses_lib.add(
        responses_lib.GET, API_URL,
        body=json.dumps(api_page2), status=200,
        content_type="application/json",
        headers={"X-WP-TotalPages": "2", "X-WP-Total": "1"},
    )
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = JujuyNoticiasScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "jujuynoticias"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

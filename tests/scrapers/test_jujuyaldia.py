import inspect
from datetime import date
from pathlib import Path

import pytest
import responses as responses_lib

from femiscraper.scrapers.base import DEFAULT_USER_AGENT
from femiscraper.scrapers.jujuyaldia import BASE_URL, LISTADO_URL, JujuyAlDiaScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "jujuyaldia"

_ARTICLE_URL = "https://www.jujuyaldia.com.ar/2026/04/19/provenia-de-jujuy-a-tiros-intentaron-asaltar-un-camion-en-salta/"
_ARTICLE_DATE = date(2026, 4, 19)


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return JujuyAlDiaScraper(fecha_limite=date(2025, 1, 1))


def test_links_listado(scraper, listado_html):
    urls = scraper._links_listado(listado_html)
    assert len(urls) >= 1
    assert all("/2" in u for u in urls), "todas las URLs deben tener /YYYY/ en el path"
    assert all(u.startswith(BASE_URL) for u in urls)
    assert len(urls) == len(set(urls))


def test_fecha_desde_url(scraper):
    result = scraper._fecha_desde_url("https://www.jujuyaldia.com.ar/2025/03/15/nota/")
    assert result == date(2025, 3, 15)


def test_fecha_desde_url_invalida(scraper):
    assert scraper._fecha_desde_url("https://www.jujuyaldia.com.ar/category/policiales/") is None
    assert scraper._fecha_desde_url("https://www.jujuyaldia.com.ar/about/") is None


def test_parsear_articulo(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html)
    assert art is not None
    assert art.url == _ARTICLE_URL
    assert art.titulo != ""
    assert art.contenido != ""
    assert art.contenido_crudo != ""
    assert art.fecha == _ARTICLE_DATE
    assert art.fuente == "jujuyaldia"


def test_parsear_articulo_sin_content_div(scraper):
    html = "<html><body><h1 class='entry-title'>Título</h1></body></html>"
    assert scraper._parsear_articulo(_ARTICLE_URL, html) is None


def test_stop_en_fecha_limite(scraper):
    url_vieja = "https://www.jujuyaldia.com.ar/2024/12/31/nota-vieja/"
    fecha = scraper._fecha_desde_url(url_vieja)
    assert fecha is not None
    assert fecha < scraper.fecha_limite


def test_scrape_es_generator():
    assert inspect.isgeneratorfunction(JujuyAlDiaScraper.scrape)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, listado_html, articulo_html):
    listado_minimal = f"""
    <html><body>
      <article class="l-post small-post">
        <a href="{_ARTICLE_URL}">Provenía de Jujuy</a>
      </article>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, LISTADO_URL, body=listado_minimal, status=200)
    responses_lib.add(responses_lib.GET, f"{LISTADO_URL}/page/2/", status=404)
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = JujuyAlDiaScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    ua_sent = responses_lib.calls[0].request.headers.get("User-Agent", "")
    assert "Mozilla" in ua_sent, f"User-Agent browser esperado, recibido: {ua_sent!r}"
    assert ua_sent == DEFAULT_USER_AGENT

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "jujuyaldia"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

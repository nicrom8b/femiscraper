import inspect
from datetime import date
from pathlib import Path

import pytest
import responses as responses_lib

from femiscraper.scrapers.portaldelnorte import BASE_URL, LISTADO_URL, PortalDelNorteScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "portaldelnorte"

_ARTICLE_URL = "https://portaldelnortejujuy.com.ar/2026/03/15/test-articulo-fixture-portaldelnorte/"
_ARTICLE_DATE = date(2026, 3, 15)


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return PortalDelNorteScraper(fecha_limite=date(2026, 1, 1))


def test_links_listado_extrae_urls(scraper, listado_html):
    urls = scraper._links_listado(listado_html)
    assert len(urls) > 0
    assert all(u.startswith(BASE_URL) for u in urls)
    assert len(urls) == len(set(urls))


def test_links_listado_no_incluye_seccion(scraper, listado_html):
    urls = scraper._links_listado(listado_html)
    assert not any("/category/" in u for u in urls)
    assert not any("/author/" in u for u in urls)


def test_fecha_desde_url(scraper):
    assert scraper._fecha_desde_url(_ARTICLE_URL) == _ARTICLE_DATE
    assert scraper._fecha_desde_url("https://portaldelnortejujuy.com.ar/sin-fecha/") is None


def test_parsear_articulo_produce_raw_article(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html, _ARTICLE_DATE)
    assert art.url == _ARTICLE_URL
    assert art.titulo != ""
    assert art.contenido != ""
    assert art.contenido_crudo != ""
    assert art.fecha == _ARTICLE_DATE
    assert art.fuente == "portaldelnorte"


def test_scrape_es_generator():
    assert inspect.isgeneratorfunction(PortalDelNorteScraper.scrape)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    listado_minimal = f"""
    <html><body>
      <article class="post">
        <a href="{_ARTICLE_URL}">Efectivos salvaron a un hombre</a>
      </article>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, LISTADO_URL, body=listado_minimal, status=200)
    responses_lib.add(responses_lib.GET, f"{LISTADO_URL}/page/2/", status=404)
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = PortalDelNorteScraper(
        fecha_limite=date(2026, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "portaldelnorte"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

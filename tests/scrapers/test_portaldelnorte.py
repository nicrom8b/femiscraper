import inspect
from datetime import date
from pathlib import Path

import pytest
import responses as responses_lib

from femiscraper.scrapers.portaldelnorte import BASE_URL, LISTADO_URL, PortalDelNorteScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "portaldelnorte"

_ARTICLE_URL = "https://portaldelnorte.com/intenso-operativo-policial-con-apoyo-aereo-en-la-ciudad/"
_ARTICLE_DATE = date(2026, 3, 25)


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return PortalDelNorteScraper(fecha_limite=date(2025, 1, 1))


def test_links_listado_extrae_urls(scraper, listado_html):
    urls = scraper._links_listado(listado_html)
    assert len(urls) == 3
    assert all(u.startswith(BASE_URL) for u in urls)
    assert len(urls) == len(set(urls))


def test_links_listado_no_incluye_seccion(scraper, listado_html):
    urls = scraper._links_listado(listado_html)
    assert not any("/policiales" == u.rstrip("/").replace(BASE_URL, "") for u in urls)
    assert not any("/author/" in u for u in urls)
    assert not any("/category/" in u for u in urls)


def test_parsear_articulo_produce_raw_article(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html)
    assert art is not None
    assert art.url == _ARTICLE_URL
    assert art.titulo != ""
    assert art.contenido != ""
    assert art.contenido_crudo != ""
    assert art.fecha == _ARTICLE_DATE
    assert art.fuente == "portaldelnorte"


def test_parsear_articulo_retorna_none_sin_fecha(scraper):
    html = "<html><body><h1>Sin fecha</h1><div class='mvp-post-soc-in'><p>Contenido</p></div></body></html>"
    assert scraper._parsear_articulo(_ARTICLE_URL, html) is None


def test_parsear_articulo_retorna_none_sin_contenido(scraper):
    html = "<html><body><time datetime='2026-03-25'>25 Mar</time><h1>Título</h1></body></html>"
    assert scraper._parsear_articulo(_ARTICLE_URL, html) is None


def test_scrape_es_generator():
    assert inspect.isgeneratorfunction(PortalDelNorteScraper.scrape)


_OTHER_URLS = [
    "https://portaldelnorte.com/golpe-al-contrabando-en-el-norte-operacion-banum-desarticula-red-que-operaba-entre-rivera-y-tacuarembo/",
    "https://portaldelnorte.com/tacuarembo-investigan-homicidio-tras-una-rina-en-las-inmediaciones-de-la-plaza-del-cementerio/",
]


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, listado_html, articulo_html):
    responses_lib.add(responses_lib.GET, LISTADO_URL, body=listado_html, status=200)
    responses_lib.add(responses_lib.GET, f"{LISTADO_URL}/page/2/", status=404)
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)
    for url in _OTHER_URLS:
        responses_lib.add(responses_lib.GET, url, body="<html></html>", status=200)

    repo = NoticiaRepository(db_session)
    scraper = PortalDelNorteScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "portaldelnorte"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

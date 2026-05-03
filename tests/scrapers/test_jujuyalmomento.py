import json
from datetime import date
from pathlib import Path

import pytest
import responses as responses_lib

from femiscraper.scrapers.jujuyalmomento import BASE_URL, JujuyAlMomentoScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "jujuyalmomento"

_ARTICLE_URL = "https://www.jujuyalmomento.com/amenazas/amenazas-las-escuelas-allanaron-una-casa-la-capital-y-secuestraron-celulares-n200777"


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return JujuyAlMomentoScraper(fecha_limite=date(2025, 1, 1))


def test_links_listado(scraper, listado_html):
    links = scraper._links_listado(listado_html)
    assert len(links) >= 1
    assert all("-n" in url for url in links)
    assert len(links) == len(set(links))


def test_parsear_articulo(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html)
    assert art is not None
    assert art.url == _ARTICLE_URL
    assert art.titulo
    assert art.contenido
    assert isinstance(art.fecha, date)
    assert art.fuente == "jujuyalmomento"


def test_json_ld_lista(scraper):
    ld = [
        {"@type": "BreadcrumbList", "itemListElement": []},
        {"@type": "NewsArticle", "headline": "Test", "datePublished": "2025-03-01"},
    ]
    html = f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head></html>'
    news = scraper._parsear_json_ld(html)
    assert news is not None
    assert news["@type"] == "NewsArticle"
    assert news["headline"] == "Test"


def test_fecha_limite(scraper, articulo_html):
    # El artículo es de 2026 — con fecha_limite en 2027 debería ser descartado
    scraper_futuro = JujuyAlMomentoScraper(fecha_limite=date(2027, 1, 1))
    art = scraper_futuro._parsear_articulo(_ARTICLE_URL, articulo_html)
    # _parsear_articulo no aplica fecha_limite, eso lo hace scrape()
    # Verificamos que la fecha parseada es correcta para que scrape() pueda decidir
    assert art is not None
    assert art.fecha < date(2027, 1, 1)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    listado_minimal = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Amenazas escuelas</a>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, BASE_URL, body=listado_minimal, status=200)
    responses_lib.add(
        responses_lib.GET, f"{BASE_URL}?page=2", body="<html></html>", status=200
    )
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = JujuyAlMomentoScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

import re
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib
from sqlalchemy import delete

from femiscraper.scrapers.somosjujuy import POLICIALES_URL, SomosJujuyScraper
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "somosjujuy"

_ARTICLE_URL = "https://www.somosjujuy.com.ar/policiales/tragedia-ruta-62-hombre-murio-tras-vuelco-una-camioneta-n116737"


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


def test_extraer_links(listado_html):
    scraper = SomosJujuyScraper(fecha_limite=date(2025, 1, 1))
    links = scraper._extraer_links(listado_html)
    assert len(links) > 0
    assert all("/policiales/" in url for url in links)
    assert all(re.search(r"-n\d+$", url) for url in links)
    assert len(links) == len(set(links))


def test_parse_articulo(articulo_html):
    scraper = SomosJujuyScraper(fecha_limite=date(2025, 1, 1))
    articulo = scraper._parse_articulo(articulo_html, _ARTICLE_URL)
    assert articulo is not None
    assert articulo.url == _ARTICLE_URL
    assert articulo.titulo
    assert articulo.contenido
    assert articulo.fecha is not None
    assert isinstance(articulo.fecha, date)
    assert articulo.fuente == "somosjujuy"


@responses_lib.activate
def test_paginacion_fin_por_contenido_duplicado():
    listado_sin_articulos = (
        "<html><body><a href='/policiales/nav'>Policiales</a></body></html>"
    )
    responses_lib.add(
        responses_lib.GET, POLICIALES_URL, body=listado_sin_articulos, status=200
    )
    responses_lib.add(
        responses_lib.GET,
        f"{POLICIALES_URL}?page=2",
        body=listado_sin_articulos,
        status=200,
    )
    scraper = SomosJujuyScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    results = list(scraper.scrape())
    assert results == []


@responses_lib.activate
def test_scrape_saltea_articulo_ya_existente_sin_descargar_detalle():
    listado_p1 = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Tragedia ruta 62</a>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, POLICIALES_URL, body=listado_p1, status=200)
    responses_lib.add(responses_lib.GET, f"{POLICIALES_URL}?p=2", body=listado_p1, status=200)

    repo_mock = MagicMock()
    repo_mock.existe.return_value = True

    scraper = SomosJujuyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)
    articulos = list(scraper.scrape(repo=repo_mock))

    assert articulos == []
    repo_mock.existe.assert_called_once_with(_ARTICLE_URL)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    listado_p1 = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Tragedia ruta 62</a>
    </body></html>
    """
    responses_lib.add(
        responses_lib.GET, POLICIALES_URL, body=listado_p1, status=200
    )
    responses_lib.add(
        responses_lib.GET,
        f"{POLICIALES_URL}?p=2",
        body=listado_p1,
        status=200,
    )
    responses_lib.add(
        responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200
    )

    db_session.execute(delete(Noticia).where(Noticia.url == _ARTICLE_URL))
    db_session.flush()

    repo = NoticiaRepository(db_session)
    scraper = SomosJujuyScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape())
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

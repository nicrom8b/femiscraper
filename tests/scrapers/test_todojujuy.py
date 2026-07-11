import re
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib

from femiscraper.scrapers.todojujuy import SECCION_URL, TodoJujuyScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "todojujuy"

_ARTICLE_URL = "https://www.todojujuy.com/nota/test-n12345"


@pytest.fixture
def scraper():
    return TodoJujuyScraper(fecha_limite=date(2025, 1, 1))


def test_parsear_links_listado(scraper):
    html = (FIXTURES / "listado.html").read_text(encoding="utf-8")
    urls = scraper._links_listado(html)
    assert len(urls) >= 1
    assert all(re.search(r"n\d+$", u) for u in urls)
    assert len(urls) == len(set(urls))


def test_parsear_articulo(scraper):
    html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
    articulo = scraper._parsear_articulo(_ARTICLE_URL, html)
    assert articulo is not None
    assert articulo.url == _ARTICLE_URL
    assert articulo.fuente == "todojujuy"
    assert articulo.titulo != ""
    assert articulo.contenido != ""
    assert "Copyright" not in articulo.contenido
    assert "Sumate al Canal" not in articulo.contenido
    assert articulo.fecha == date(2025, 3, 15)
    assert articulo.contenido_crudo != ""


def test_parsear_fecha_formato_espanol(scraper):
    assert scraper._parsear_fecha("8 de mayo de 2025 - 12:16") == date(2025, 5, 8)
    assert scraper._parsear_fecha("31 de diciembre de 2024") == date(2024, 12, 31)
    assert scraper._parsear_fecha("texto sin fecha") is None


@responses_lib.activate
def test_scrape_saltea_articulo_ya_existente_sin_descargar_detalle():
    listado_minimal = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Test artículo</a>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, SECCION_URL, body=listado_minimal, status=200)
    responses_lib.add(
        responses_lib.GET, f"{SECCION_URL}/1", body="<html></html>", status=200
    )

    repo_mock = MagicMock(spec=NoticiaRepository)
    repo_mock.existe.return_value = True

    scraper = TodoJujuyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)
    articulos = list(scraper.scrape(repo=repo_mock))

    assert articulos == []
    repo_mock.existe.assert_called_once_with(_ARTICLE_URL)


@responses_lib.activate
def test_scrape_corta_paginacion_si_pagina_entera_ya_es_conocida():
    """Sin fetch de detalle no hay forma de chequear fecha_limite en artículos ya
    conocidos — si no cortáramos acá, seguiría paginando indefinidamente."""
    listado_pagina_0 = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Test artículo</a>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, SECCION_URL, body=listado_pagina_0, status=200)
    responses_lib.add(
        responses_lib.GET,
        f"{SECCION_URL}/1",
        body='<html><body><a href="https://www.todojujuy.com/nota/otra-n99999">Otra</a></body></html>',
        status=200,
    )

    repo_mock = MagicMock(spec=NoticiaRepository)
    repo_mock.existe.return_value = True

    scraper = TodoJujuyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)
    articulos = list(scraper.scrape(repo=repo_mock))

    assert articulos == []
    assert len(responses_lib.calls) == 1  # nunca pidió la página 1 (SECCION_URL/1)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session):
    html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
    listado_minimal = f"""
    <html><body>
      <a href="{_ARTICLE_URL}">Test artículo</a>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, SECCION_URL, body=listado_minimal, status=200)
    responses_lib.add(
        responses_lib.GET, f"{SECCION_URL}/1", body="<html></html>", status=200
    )
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = TodoJujuyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "todojujuy"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

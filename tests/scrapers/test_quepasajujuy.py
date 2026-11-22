from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib
from sqlalchemy import delete

from femiscraper.scrapers.quepasajujuy import BASE_URL, LISTADO_URL, QuePasaJujuyScraper
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "quepasajujuy"

_ARTICLE_URL = "https://www.quepasajujuy.com.ar/policiales/cayo-delivery-de-pasta-base-en-alto-comedero-se-manejaba-en-una-moto-robada/"


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return QuePasaJujuyScraper(fecha_limite=date(2025, 1, 1))


def test_parse_listado_fixture(scraper, listado_html):
    urls = scraper._parse_listado(listado_html)
    assert len(urls) >= 1
    assert all(u.startswith(BASE_URL) for u in urls)
    assert len(urls) == len(set(urls))


def test_parse_articulo_fixture(scraper, articulo_html):
    art = scraper._parse_articulo(_ARTICLE_URL, articulo_html)
    assert art is not None
    assert art.url == _ARTICLE_URL
    assert art.titulo != ""
    assert art.contenido != ""
    assert isinstance(art.fecha, date)
    assert art.fuente == "quepasajujuy"
    assert art.contenido_crudo != ""
    assert art.fecha >= date(2025, 1, 1)


def test_parsear_fecha(scraper):
    assert scraper._parsear_fecha("19 Abr 2026") == date(2026, 4, 19)
    assert scraper._parsear_fecha("3 May 2025") == date(2025, 5, 3)
    assert scraper._parsear_fecha("1 Ene 2025") == date(2025, 1, 1)
    assert scraper._parsear_fecha("texto sin fecha") is None


@responses_lib.activate
def test_scrape_saltea_articulo_ya_existente_sin_descargar_detalle():
    listado_minimal = f"""
    <html><body>
      <article class="item news withlink">
        <a href="{_ARTICLE_URL}">Test</a>
      </article>
    </body></html>
    """
    responses_lib.add(responses_lib.GET, f"{LISTADO_URL}?page=1", body=listado_minimal, status=200)
    responses_lib.add(responses_lib.GET, f"{LISTADO_URL}?page=2", body="<html></html>", status=200)

    repo_mock = MagicMock()
    repo_mock.existe.return_value = True

    scraper = QuePasaJujuyScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)
    articulos = list(scraper.scrape(repo=repo_mock))

    assert articulos == []
    repo_mock.existe.assert_called_once_with(_ARTICLE_URL)


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html, listado_html):
    listado_minimal = """
    <html><body>
      <article class="item news withlink">
        <a href="/policiales/cayo-delivery-de-pasta-base-en-alto-comedero-se-manejaba-en-una-moto-robada/">Test</a>
      </article>
    </body></html>
    """
    responses_lib.add(
        responses_lib.GET, f"{LISTADO_URL}?page=1", body=listado_minimal, status=200
    )
    responses_lib.add(
        responses_lib.GET, f"{LISTADO_URL}?page=2", body="<html></html>", status=200
    )
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    db_session.execute(delete(Noticia).where(Noticia.url == _ARTICLE_URL))
    db_session.flush()

    repo = NoticiaRepository(db_session)
    scraper = QuePasaJujuyScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape())
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "quepasajujuy"

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA


def test_usa_user_agent_propio_porque_el_sitio_bloquea_navegadores():
    """Desde el 2026-11-12 el sitio responde 403 a User-Agents de Chrome."""
    from femiscraper.scrapers.base import DEFAULT_USER_AGENT, USER_AGENT_FEMISCRAPER
    from femiscraper.scrapers.todojujuy import TodoJujuyScraper

    qp = QuePasaJujuyScraper(fecha_limite=date(2025, 1, 1))
    otro = TodoJujuyScraper(fecha_limite=date(2025, 1, 1))

    assert qp._session.headers["User-Agent"] == USER_AGENT_FEMISCRAPER
    assert "Chrome" not in USER_AGENT_FEMISCRAPER and "femiscraper" in USER_AGENT_FEMISCRAPER
    assert otro._session.headers["User-Agent"] == DEFAULT_USER_AGENT

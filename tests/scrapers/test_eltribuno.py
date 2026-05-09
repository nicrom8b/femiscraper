from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup
from sqlalchemy import delete

from femiscraper.scrapers.eltribuno import ElTribunoScraper
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "eltribuno"


@pytest.fixture
def scraper():
    return ElTribunoScraper(fecha_limite=date(2025, 1, 1))


def test_extraer_fecha_url_valida(scraper):
    url = "https://eltribunodejujuy.com/policiales/2025-3-15-0-0-0-titulo-noticia"
    assert scraper._extraer_fecha_url(url) == date(2025, 3, 15)


def test_extraer_fecha_url_invalida(scraper):
    assert scraper._extraer_fecha_url("https://eltribunodejujuy.com/seccion/policiales") is None
    assert scraper._extraer_fecha_url("https://eltribunodejujuy.com/contacto") is None


def test_links_listado_con_fixture(scraper):
    html = (FIXTURES / "listado.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    links = scraper._links_listado(soup)
    assert len(links) > 0
    assert all("eltribunodejujuy.com" in url for url in links)


def test_links_listado_filtra_dominio_externo(scraper):
    html = """
    <html><body>
      <article class="nota">
        <a href="/policiales/2026-1-1-0-0-0-noticia-jujuy">Jujuy</a>
      </article>
      <article class="nota">
        <a href="https://www.eltribuno.com/salta/2026-1-1-0-0-0-noticia-salta">Salta</a>
      </article>
    </body></html>
    """
    soup = BeautifulSoup(html, "html.parser")
    links = scraper._links_listado(soup)
    assert len(links) == 1
    assert "eltribunodejujuy.com" in links[0]


def test_parsear_articulo_con_fixture(scraper):
    url = "https://eltribunodejujuy.com/policiales/2026-4-18-23-41-0-recuperaron-motocicleta-con-pedido-de-secuestro"
    html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
    raw = scraper._parsear_articulo(url, html, date(2026, 4, 18))
    assert raw.url == url
    assert raw.titulo
    assert raw.contenido
    assert "<" in raw.contenido_crudo
    assert raw.fecha == date(2026, 4, 18)
    assert raw.fuente == "eltribuno"


def test_scrape_detiene_en_fecha_limite():
    scraper = ElTribunoScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)

    listado_html = """
    <html><body>
      <article class="nota"><a href="/policiales/2025-3-15-0-0-0-noticia-reciente">Reciente</a></article>
      <article class="nota"><a href="/policiales/2024-12-10-0-0-0-noticia-antigua">Antigua</a></article>
    </body></html>
    """
    articulo_html = """
    <html><body>
      <h1 class="articulo__titulo">Noticia reciente</h1>
      <div class="articulo__cuerpo"><p>Contenido del artículo.</p></div>
    </body></html>
    """

    with patch.object(scraper, "_get", side_effect=[listado_html, articulo_html]) as mock_get:
        results = list(scraper.scrape())

    assert len(results) == 1
    assert results[0].fecha == date(2025, 3, 15)
    assert mock_get.call_count == 2  # listado + 1 artículo (el antiguo no llega a GET)


def test_scrape_corta_si_pagina_sin_fechas_parseables():
    scraper = ElTribunoScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)

    listado_sin_fechas = """
    <html><body>
      <article class="nota"><a href="/seccion/policiales">No es nota</a></article>
      <article class="nota"><a href="/contacto">Tampoco</a></article>
    </body></html>
    """

    with patch.object(scraper, "_get", side_effect=[listado_sin_fechas]) as mock_get:
        results = list(scraper.scrape())

    assert results == []
    assert mock_get.call_count == 1


@pytest.mark.integration
def test_integracion_guardar_articulo(db_session):
    from femiscraper.scrapers.base import RawArticle

    repo = NoticiaRepository(session=db_session)
    raw = RawArticle(
        url="https://eltribunodejujuy.com/policiales/2025-3-15-0-0-0-femicidio-test",
        titulo="Femicidio en Jujuy",
        contenido="Contenido de prueba.",
        contenido_crudo='<div class="articulo__cuerpo"><p>Contenido de prueba.</p></div>',
        fecha=date(2025, 3, 15),
        fuente="eltribuno",
    )

    db_session.execute(delete(Noticia).where(Noticia.url == raw.url))
    db_session.flush()

    result, noticia = repo.guardar(raw)
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "eltribuno"
    assert noticia.clasificacion == "sin_clasificar"

    result2, noticia2 = repo.guardar(raw)
    assert result2 == GuardarResult.DUPLICADA
    assert noticia2 is None

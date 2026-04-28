from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from bs4 import BeautifulSoup

from femiscraper.scrapers.eltribuno import ElTribunoScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "eltribuno"


@pytest.fixture
def scraper():
    return ElTribunoScraper(fecha_limite=date(2025, 1, 1))


# --- 3.2: fecha extraída de URL válida ---

def test_extraer_fecha_url_valida(scraper):
    url = "https://www.eltribuno.com/jujuy/2025-3-15-0-0-0-titulo-noticia"
    assert scraper._extraer_fecha_url(url) == date(2025, 3, 15)


# --- 3.3: URL sin patrón de fecha ---

def test_extraer_fecha_url_invalida(scraper):
    assert scraper._extraer_fecha_url("https://www.eltribuno.com/jujuy/policiales") is None
    assert scraper._extraer_fecha_url("https://www.eltribuno.com/categoria/policiales") is None


# --- 3.4: links del listado con fixture ---

def test_links_listado_con_fixture(scraper):
    html = (FIXTURES / "listado.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    links = scraper._links_listado(soup)
    assert len(links) > 0
    assert all("eltribuno.com" in url for url in links)


# --- 3.5: parsear artículo con fixture ---

def test_parsear_articulo_con_fixture(scraper):
    url = "https://www.eltribuno.com/policiales/2026-4-18-23-41-0-recuperaron-motocicleta-con-pedido-de-secuestro"
    html = (FIXTURES / "articulo.html").read_text(encoding="utf-8")
    raw = scraper._parsear_articulo(url, html, date(2025, 3, 15))
    assert raw.url == url
    assert raw.titulo
    assert raw.contenido
    assert "<" in raw.contenido_crudo
    assert raw.fecha == date(2025, 3, 15)
    assert raw.fuente == "eltribuno"


# --- 3.6: scrape se detiene en fecha límite ---

def test_scrape_detiene_en_fecha_limite():
    scraper = ElTribunoScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)

    listado_html = """
    <html><body>
      <article><a href="/policiales/2025-3-15-0-0-0-noticia-reciente">Reciente</a><h2>Reciente</h2></article>
      <article><a href="/policiales/2024-12-10-0-0-0-noticia-antigua">Antigua</a><h2>Antigua</h2></article>
    </body></html>
    """
    articulo_html = """
    <html><body>
      <h1>Noticia reciente</h1>
      <article><p>Contenido del artículo.</p></article>
    </body></html>
    """

    with patch.object(scraper, "_get", side_effect=[listado_html, articulo_html]) as mock_get:
        results = list(scraper.scrape())

    assert len(results) == 1
    assert results[0].fecha == date(2025, 3, 15)
    assert mock_get.call_count == 2  # listado + 1 artículo (el antiguo no llega a GET)


# --- 3.7: scrape salta URLs existentes ---

def test_scrape_salta_url_existente():
    scraper = ElTribunoScraper(fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0)

    listado_html = """
    <html><body>
      <article><a href="/policiales/2025-3-15-0-0-0-noticia-a">Noticia A</a><h2>A</h2></article>
      <article><a href="/policiales/2025-4-10-0-0-0-noticia-b">Noticia B</a><h2>B</h2></article>
    </body></html>
    """

    mock_repo = MagicMock()
    mock_repo.existe.return_value = True

    empty_html = "<html><body></body></html>"
    with patch.object(scraper, "_get", side_effect=[listado_html, empty_html]) as mock_get:
        results = list(scraper.scrape(repo=mock_repo))

    assert results == []
    # página 1 (artículos existentes, saltados) + página 2 (vacía, corta el loop)
    # nunca se llama _get para artículos individuales
    assert mock_get.call_count == 2


# --- 4.1: test de integración con DB real ---

@pytest.mark.integration
def test_integracion_guardar_articulo(db_session):
    from femiscraper.scrapers.base import RawArticle

    repo = NoticiaRepository(session=db_session)
    raw = RawArticle(
        url="https://www.eltribuno.com/jujuy/policiales/2025-3-15-0-0-0-femicidio-test",
        titulo="Femicidio en Jujuy",
        contenido="Contenido de prueba.",
        contenido_crudo="<article><p>Contenido de prueba.</p></article>",
        fecha=date(2025, 3, 15),
        fuente="eltribuno",
    )

    result, noticia = repo.guardar(raw)
    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.fuente == "eltribuno"
    assert noticia.clasificacion == "sin_clasificar"

    result2, noticia2 = repo.guardar(raw)
    assert result2 == GuardarResult.DUPLICADA
    assert noticia2 is None

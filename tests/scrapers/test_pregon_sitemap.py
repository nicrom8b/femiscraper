"""Modo de recuperación por sitemap (`scrape --fuente pregon --sitemap`)."""

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib

from femiscraper.scrapers.pregon import SITEMAP_URL, PregonScraper

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "pregon"
NOTA = "https://www.pregon.com.ar/nota"


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


def _variante(html: str, seccion: str = "POLICIAL", fecha: str = "20-11-2026") -> str:
    return html.replace('"articleSection":"POLICIAL"', f'"articleSection":"{seccion}"').replace(
        '"datePublished":"06-04-2026"', f'"datePublished":"{fecha}"'
    )


def _sitemap(*urls: str) -> str:
    cuerpo = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return f'<?xml version="1.0"?><urlset>{cuerpo}</urlset>'


def _scraper(**kw) -> PregonScraper:
    kw.setdefault("fecha_desde", date(2026, 11, 6))
    kw.setdefault("fecha_hasta", date(2026, 12, 9))
    return PregonScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0, sitemap=True, **kw
    )


@responses_lib.activate
def test_sitemap_filtra_agencia_guardadas_seccion_y_ventana(articulo_html):
    nueva = f"{NOTA}/31390/2026/11/apunalo-a-su-pareja"
    agencia = f"{NOTA}/-75516/2026/11/nota-de-agencia"
    guardada = f"{NOTA}/31399/2026/12/no-habia-nadie-en-la-casa"  # en la base: .../no-habia
    deportes = f"{NOTA}/31391/2026/11/boca-gano"
    fuera_fecha = f"{NOTA}/31420/2026/12/del-diez"
    mes_viejo = f"{NOTA}/31300/2026/10/de-octubre"
    seccion_jujuy = "https://www.pregon.com.ar/jujuy"
    responses_lib.add(
        responses_lib.GET,
        SITEMAP_URL,
        body=_sitemap(seccion_jujuy, nueva, agencia, guardada, deportes, fuera_fecha, mes_viejo),
        status=200,
    )
    responses_lib.add(responses_lib.GET, nueva, body=_variante(articulo_html), status=200)
    responses_lib.add(
        responses_lib.GET, deportes, body=_variante(articulo_html, seccion="DEPORTES"), status=200
    )
    responses_lib.add(
        responses_lib.GET, fuera_fecha, body=_variante(articulo_html, fecha="10-12-2026"), status=200
    )

    repo = MagicMock()
    repo.existe_prefijo.side_effect = lambda p: p == f"{NOTA}/31399/"

    articulos = list(_scraper().scrape(repo=repo))

    assert [a.url for a in articulos] == [nueva]
    assert articulos[0].fecha == date(2026, 11, 20)
    pedidas = {c.request.url for c in responses_lib.calls}
    assert agencia not in pedidas
    assert guardada not in pedidas
    assert mes_viejo not in pedidas


@responses_lib.activate
def test_sitemap_no_toca_el_endpoint_ajax(articulo_html):
    nueva = f"{NOTA}/31390/2026/11/apunalo-a-su-pareja"
    responses_lib.add(responses_lib.GET, SITEMAP_URL, body=_sitemap(nueva), status=200)
    responses_lib.add(responses_lib.GET, nueva, body=_variante(articulo_html), status=200)

    assert len(list(_scraper().scrape(repo=None))) == 1
    assert all(c.request.method == "GET" for c in responses_lib.calls)


@responses_lib.activate
def test_sitemap_dedupica_ids_repetidos(articulo_html):
    a = f"{NOTA}/31390/2026/11/apunalo-a-su-pareja"
    b = f"{NOTA}/31390/2026/11/apunalo-a-su"
    responses_lib.add(responses_lib.GET, SITEMAP_URL, body=_sitemap(a, b), status=200)
    responses_lib.add(responses_lib.GET, a, body=_variante(articulo_html), status=200)

    assert [x.url for x in _scraper().scrape(repo=None)] == [a]


def test_sitemap_requiere_fecha_desde():
    with pytest.raises(ValueError):
        PregonScraper(fecha_limite=date(2025, 1, 1), sitemap=True)


@responses_lib.activate
def test_sitemap_informa_total(articulo_html, caplog):
    nueva = f"{NOTA}/31390/2026/11/apunalo-a-su-pareja"
    responses_lib.add(responses_lib.GET, SITEMAP_URL, body=_sitemap(nueva), status=200)
    responses_lib.add(responses_lib.GET, nueva, body=_variante(articulo_html), status=200)

    with caplog.at_level("INFO", logger="femiscraper.scrapers.pregon"):
        list(_scraper().scrape())

    assert "1 notas revisadas, 1 de Policial" in caplog.text

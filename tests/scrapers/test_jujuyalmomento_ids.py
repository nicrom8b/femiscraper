"""Modo de recuperación por rango de ids (`scrape --ids`)."""

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib

from femiscraper.scrapers.jujuyalmomento import JujuyAlMomentoScraper, parsear_rango_ids

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "jujuyalmomento"
SITIO = "https://www.jujuyalmomento.com"


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


def _variante(html: str, seccion: str = "Policiales", fecha: str = "2026-04-17") -> str:
    return html.replace('"articleSection":"Policiales"', f'"articleSection":"{seccion}"').replace(
        '"datePublished":"2026-04-17', f'"datePublished":"{fecha}'
    )


def _redirige(id_: int, destino: str) -> None:
    responses_lib.add(
        responses_lib.HEAD, f"{SITIO}/-n{id_}", status=301, headers={"Location": destino}
    )


def _scraper(**kw) -> JujuyAlMomentoScraper:
    return JujuyAlMomentoScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0, **kw
    )


@responses_lib.activate
def test_ids_guarda_solo_policiales_nuevas(articulo_html):
    poli = f"{SITIO}/robo/un-robo-n100"
    otra = f"{SITIO}/comunidades/reclamo-n101"
    guardada = f"{SITIO}/choque/un-choque-n102"
    _redirige(100, "/robo/un-robo-n100")  # relativo, como responde el sitio
    _redirige(101, otra)
    _redirige(102, "/choque/un-choque-n102")
    _redirige(103, SITIO)  # id inexistente: redirige a la home
    responses_lib.add(responses_lib.GET, poli, body=_variante(articulo_html), status=200)
    responses_lib.add(
        responses_lib.GET, otra, body=_variante(articulo_html, seccion="Jujuy"), status=200
    )

    repo = MagicMock()
    repo.existe.side_effect = lambda url: url == guardada

    articulos = list(_scraper(ids=range(100, 104)).scrape(repo=repo))

    assert [a.url for a in articulos] == [poli]
    assert articulos[0].fuente == "jujuyalmomento"
    pedidas = [(c.request.method, c.request.url) for c in responses_lib.calls]
    assert ("GET", guardada) not in pedidas
    assert not any(m == "GET" and u.rstrip("/") == SITIO for m, u in pedidas)


@responses_lib.activate
def test_ids_respeta_ventana_de_fechas(articulo_html):
    dentro = f"{SITIO}/robo/dentro-n200"
    fuera = f"{SITIO}/robo/fuera-n201"
    _redirige(200, dentro)
    _redirige(201, fuera)
    responses_lib.add(
        responses_lib.GET, dentro, body=_variante(articulo_html, fecha="2026-11-30"), status=200
    )
    responses_lib.add(
        responses_lib.GET, fuera, body=_variante(articulo_html, fecha="2026-12-17"), status=200
    )

    scraper = _scraper(
        ids=range(200, 202), fecha_desde=date(2026, 11, 22), fecha_hasta=date(2026, 12, 16)
    )
    assert [a.url for a in scraper.scrape(repo=None)] == [dentro]


@responses_lib.activate
def test_ids_id_que_responde_404_no_corta(articulo_html):
    poli = f"{SITIO}/robo/un-robo-n301"
    responses_lib.add(responses_lib.HEAD, f"{SITIO}/-n300", status=404)
    _redirige(301, poli)
    responses_lib.add(responses_lib.GET, poli, body=_variante(articulo_html), status=200)

    assert [a.url for a in _scraper(ids=range(300, 302)).scrape()] == [poli]


@pytest.mark.parametrize(
    "texto, esperado",
    [("210262-211274", range(210262, 211275)), ("5-5", range(5, 6))],
)
def test_parsear_rango_ids(texto, esperado):
    assert parsear_rango_ids(texto) == esperado


@pytest.mark.parametrize("texto", ["10", "a-b", "20-10", "-5-10"])
def test_parsear_rango_ids_invalido(texto):
    with pytest.raises(ValueError):
        parsear_rango_ids(texto)


@responses_lib.activate
def test_ids_informa_avance_y_total(articulo_html, caplog):
    poli = f"{SITIO}/robo/un-robo-n400"
    _redirige(400, poli)
    _redirige(401, SITIO)
    responses_lib.add(responses_lib.GET, poli, body=_variante(articulo_html), status=200)

    with caplog.at_level("INFO", logger="femiscraper.scrapers.jujuyalmomento"):
        list(_scraper(ids=range(400, 402)).scrape())

    assert "fin del recorrido de 2 ids, 1 de Policiales" in caplog.text

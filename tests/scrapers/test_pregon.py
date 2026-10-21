import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import responses as responses_lib

from femiscraper.scrapers.pregon import AJAX_URL, BASE_URL, PregonScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

FIXTURES = Path(__file__).parent.parent / "fixtures" / "html" / "pregon"

_ARTICLE_URL = "https://www.pregon.com.ar/nota/29720/"


@pytest.fixture
def listado_html():
    return FIXTURES.joinpath("listado.html").read_text(encoding="utf-8")


@pytest.fixture
def articulo_html():
    return FIXTURES.joinpath("articulo.html").read_text(encoding="utf-8")


@pytest.fixture
def scraper():
    return PregonScraper(fecha_limite=date(2025, 1, 1))


def test_links_pagina_inicial(scraper, listado_html):
    links = scraper._links_pagina_inicial(listado_html)
    assert len(links) >= 1
    assert all("pregon.com.ar/nota/" in url for url in links)
    assert len(links) == len(set(links))


def test_construir_payload(scraper):
    ids = [100, 200, 300]
    payload = scraper._construir_payload(ids)
    assert payload["action"] == "Lastest"
    assert payload["ContentsExist"] == ids
    assert payload["quantity"] == 100
    assert payload["section"] == 91


def test_parsear_fecha_dd_mm_yyyy(scraper):
    assert scraper._parsear_fecha_dd_mm_yyyy("17-06-2025") == date(2025, 6, 17)
    assert scraper._parsear_fecha_dd_mm_yyyy("06-04-2026") == date(2026, 4, 6)
    assert scraper._parsear_fecha_dd_mm_yyyy("01-01-2025") == date(2025, 1, 1)


def test_parsear_fecha_invalida(scraper):
    with pytest.raises(ValueError):
        scraper._parsear_fecha_dd_mm_yyyy("2025-06-17")
    with pytest.raises(ValueError):
        scraper._parsear_fecha_dd_mm_yyyy("not-a-date")


def test_parsear_articulo(scraper, articulo_html):
    art = scraper._parsear_articulo(_ARTICLE_URL, articulo_html)
    assert art is not None
    assert art.url == _ARTICLE_URL
    assert art.titulo
    assert art.fecha == date(2026, 4, 6)
    assert art.fuente == "pregon"


@responses_lib.activate
def test_backfill_no_corta_con_primera_pagina_conocida(articulo_html):
    """En backfill, que la primera página ya esté en la DB no significa que no
    haya histórico más abajo: hay que seguir paginando por el AJAX."""
    old_url = "https://www.pregon.com.ar/nota/12345/"
    listado = f'<h4 class="titulo"><a href="{_ARTICLE_URL}">Reciente</a></h4>'
    ajax_con_nota = json.dumps({
        "nota": f'<h4 class="titulo"><a href="{old_url}">Vieja</a></h4>',
        "contenidos": [12345],
    })
    ajax_vacio = json.dumps({"nota": "", "contenidos": []})
    responses_lib.add(responses_lib.GET, BASE_URL, body=listado, status=200)
    responses_lib.add(
        responses_lib.POST, AJAX_URL, body=ajax_con_nota, status=200,
        content_type="application/json",
    )
    responses_lib.add(
        responses_lib.POST, AJAX_URL, body=ajax_vacio, status=200,
        content_type="application/json",
    )
    responses_lib.add(responses_lib.GET, old_url, body=articulo_html, status=200)

    repo = MagicMock()
    repo.existe.side_effect = lambda u: u == _ARTICLE_URL  # solo la reciente es conocida

    scraper = PregonScraper(
        fecha_limite=date(2025, 1, 1),
        fecha_desde=date(2021, 1, 1),
        delay_articulo=0, delay_pagina=0,
    )
    articulos = list(scraper.scrape(repo=repo))

    assert [a.url for a in articulos] == [old_url]
    assert any(str(c.request.url) == AJAX_URL for c in responses_lib.calls)


@responses_lib.activate
def test_respuesta_no_json_corta_sin_abortar():
    listado = f'<h4 class="titulo"><a href="{_ARTICLE_URL}">Reciente</a></h4>'
    responses_lib.add(responses_lib.GET, BASE_URL, body=listado, status=200)
    responses_lib.add(responses_lib.POST, AJAX_URL, body="<html>rate limit</html>", status=200)

    repo = MagicMock()
    repo.existe.return_value = True  # la primera página ya es conocida

    scraper = PregonScraper(
        fecha_limite=date(2025, 1, 1),
        fecha_desde=date(2021, 1, 1),
        delay_articulo=0, delay_pagina=0,
    )
    # No debe levantar excepción: corta la corrida y deja que el runner commitee.
    list(scraper.scrape(repo=repo))


@responses_lib.activate
def test_http_400_corta_sin_abortar():
    listado = f'<h4 class="titulo"><a href="{_ARTICLE_URL}">Reciente</a></h4>'
    responses_lib.add(responses_lib.GET, BASE_URL, body=listado, status=200)
    responses_lib.add(responses_lib.POST, AJAX_URL, body="bad request", status=400)

    repo = MagicMock()
    repo.existe.return_value = True

    scraper = PregonScraper(
        fecha_limite=date(2025, 1, 1),
        fecha_desde=date(2021, 1, 1),
        delay_articulo=0, delay_pagina=0,
    )
    list(scraper.scrape(repo=repo))  # no debe propagar HTTPError


@pytest.mark.integration
@responses_lib.activate
def test_integracion_guardar_y_deduplicar(db_session, articulo_html):
    listado_minimal = f"""
    <html><body>
      <h4 class="titulo"><a href="{_ARTICLE_URL}">Golpe comando</a></h4>
    </body></html>
    """
    ajax_vacio = json.dumps({"nota": "", "contenidos": []})

    responses_lib.add(responses_lib.GET, BASE_URL, body=listado_minimal, status=200)
    responses_lib.add(
        responses_lib.POST, AJAX_URL, body=ajax_vacio, status=200,
        content_type="application/json",
    )
    responses_lib.add(responses_lib.GET, _ARTICLE_URL, body=articulo_html, status=200)

    repo = NoticiaRepository(db_session)
    scraper = PregonScraper(
        fecha_limite=date(2025, 1, 1), delay_articulo=0, delay_pagina=0
    )
    articulos = list(scraper.scrape(repo=repo))
    assert len(articulos) >= 1

    result, noticia = repo.guardar(articulos[0])
    assert result == GuardarResult.GUARDADA
    assert noticia is not None

    result2, _ = repo.guardar(articulos[0])
    assert result2 == GuardarResult.DUPLICADA

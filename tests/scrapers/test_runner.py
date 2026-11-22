from datetime import date
from unittest.mock import MagicMock

import pytest

from femiscraper.scrapers.base import RawArticle
from femiscraper.scrapers.runner import ScraperRunner, ScrapeStats
from femiscraper.storage.repository import GuardarResult

LIMITE = date(2025, 1, 1)


def _raw(url="http://x.com/1", titulo="T", contenido="C", fecha=date(2025, 6, 1), fuente="mock"):
    return RawArticle(url=url, titulo=titulo, contenido=contenido, contenido_crudo="", fecha=fecha, fuente=fuente)


def _mock_scraper(fuente: str, articulos: list[RawArticle], raises: Exception | None = None):
    scraper = MagicMock()
    scraper.fuente = fuente
    scraper.fecha_limite = LIMITE
    scraper.piso = LIMITE
    scraper.fecha_hasta = None
    if raises:
        scraper.scrape.side_effect = raises
    else:
        scraper.scrape.return_value = iter(articulos)
    return scraper


def _mock_repo(results: list[GuardarResult]):
    repo = MagicMock()
    repo.guardar.side_effect = [(r, None) for r in results]
    return repo


@pytest.fixture
def patched_repo(monkeypatch):
    """Patches NoticiaRepository inside runner so that constructing one returns the given mock."""
    def _patch(repo):
        monkeypatch.setattr(
            "femiscraper.scrapers.runner.NoticiaRepository",
            lambda session: repo,
        )
        return repo
    return _patch


def _session_factory():
    return MagicMock()


def test_articulo_guardado(patched_repo):
    patched_repo(_mock_repo([GuardarResult.GUARDADA]))
    runner = ScraperRunner([_mock_scraper("s", [_raw()])], _session_factory)
    [stats] = runner.run()
    assert stats.guardadas == 1
    assert stats.duplicadas == 0
    assert stats.invalidas == 0


def test_scrape_es_invocado_con_el_repo_de_la_sesion(patched_repo):
    repo = patched_repo(_mock_repo([GuardarResult.GUARDADA]))
    scraper = _mock_scraper("s", [_raw()])
    runner = ScraperRunner([scraper], _session_factory)
    runner.run()
    scraper.scrape.assert_called_once_with(repo=repo)


def test_articulo_duplicado(patched_repo):
    patched_repo(_mock_repo([GuardarResult.DUPLICADA]))
    runner = ScraperRunner([_mock_scraper("s", [_raw()])], _session_factory)
    [stats] = runner.run()
    assert stats.duplicadas == 1
    assert stats.guardadas == 0


def test_articulo_invalido_repo(patched_repo):
    patched_repo(_mock_repo([GuardarResult.INVALIDA]))
    runner = ScraperRunner([_mock_scraper("s", [_raw()])], _session_factory)
    [stats] = runner.run()
    assert stats.invalidas == 1


def test_articulo_fecha_fuera_de_rango(patched_repo):
    repo = patched_repo(_mock_repo([]))
    articulo = _raw(fecha=date(2024, 12, 31))
    runner = ScraperRunner([_mock_scraper("s", [articulo])], _session_factory)
    [stats] = runner.run()
    assert stats.invalidas == 1
    repo.guardar.assert_not_called()


def test_articulo_fuera_de_ventana_superior(patched_repo):
    repo = patched_repo(_mock_repo([]))
    articulo = _raw(fecha=date(2022, 1, 1))
    scraper = _mock_scraper("s", [articulo])
    scraper.fecha_hasta = date(2021, 12, 31)
    runner = ScraperRunner([scraper], _session_factory)
    [stats] = runner.run()
    assert stats.invalidas == 1
    repo.guardar.assert_not_called()


def test_articulo_dentro_de_ventana_historica(patched_repo):
    patched_repo(_mock_repo([GuardarResult.GUARDADA]))
    articulo = _raw(fecha=date(2021, 6, 1))
    scraper = _mock_scraper("s", [articulo])
    scraper.piso = date(2021, 1, 1)
    runner = ScraperRunner([scraper], _session_factory)
    [stats] = runner.run()
    assert stats.guardadas == 1
    assert stats.invalidas == 0


def test_suma_total_igual_a_procesados(patched_repo):
    patched_repo(_mock_repo([GuardarResult.GUARDADA, GuardarResult.DUPLICADA, GuardarResult.INVALIDA]))
    articulos = [_raw(url=f"http://x.com/{i}") for i in range(3)]
    runner = ScraperRunner([_mock_scraper("s", articulos)], _session_factory)
    [stats] = runner.run()
    assert stats.guardadas + stats.duplicadas + stats.invalidas == 3


def test_commit_periodico_durante_scrape(patched_repo, monkeypatch):
    monkeypatch.setattr("femiscraper.scrapers.runner._COMMIT_CADA", 2)
    repo = patched_repo(_mock_repo([GuardarResult.GUARDADA] * 3))
    articulos = [_raw(url=f"http://x.com/{i}") for i in range(3)]
    runner = ScraperRunner([_mock_scraper("s", articulos)], _session_factory)
    runner.run()
    assert repo.commit.called  # se persistió sin esperar al final


def test_fallo_scraper_no_detiene_otros(patched_repo):
    patched_repo(_mock_repo([GuardarResult.GUARDADA]))
    ok = _mock_scraper("ok", [_raw(fuente="ok")])
    falla = _mock_scraper("falla", [], raises=RuntimeError("boom"))
    runner = ScraperRunner([falla, ok], _session_factory)
    stats_list = runner.run()
    assert len(stats_list) == 2
    falla_stats = next(s for s in stats_list if s.fuente == "falla")
    ok_stats = next(s for s in stats_list if s.fuente == "ok")
    assert falla_stats.guardadas == 0
    assert falla_stats.duplicadas == 0
    assert falla_stats.invalidas == 0
    assert ok_stats.guardadas == 1


def test_multiples_scrapers_stats_independientes(patched_repo):
    repo = MagicMock()

    def guardar(articulo):
        if articulo.url == "http://b.com/1":
            return (GuardarResult.DUPLICADA, None)
        return (GuardarResult.GUARDADA, None)

    repo.guardar.side_effect = guardar
    patched_repo(repo)

    s1 = _mock_scraper("a", [_raw(url="http://a.com/1"), _raw(url="http://a.com/2")])
    s2 = _mock_scraper("b", [_raw(url="http://b.com/1")])
    runner = ScraperRunner([s1, s2], _session_factory)
    stats_list = runner.run()
    stats_a = next(s for s in stats_list if s.fuente == "a")
    stats_b = next(s for s in stats_list if s.fuente == "b")
    assert stats_a.guardadas == 2
    assert stats_b.duplicadas == 1


def test_max_workers_con_4_scrapers(patched_repo):
    repo = MagicMock()
    repo.guardar.return_value = (GuardarResult.GUARDADA, None)
    patched_repo(repo)

    scrapers = [
        _mock_scraper(f"s{i}", [_raw(url=f"http://x.com/{i}", fuente=f"s{i}")])
        for i in range(4)
    ]
    runner = ScraperRunner(scrapers, _session_factory, max_workers=2)
    stats_list = runner.run()
    assert len(stats_list) == 4
    assert sum(s.guardadas for s in stats_list) == 4
    assert {s.fuente for s in stats_list} == {"s0", "s1", "s2", "s3"}


def test_excepcion_aislada_devuelve_zeros(patched_repo):
    repo = MagicMock()
    repo.guardar.return_value = (GuardarResult.GUARDADA, None)
    patched_repo(repo)

    falla = _mock_scraper("falla", [], raises=RuntimeError("boom"))
    ok1 = _mock_scraper("ok1", [_raw(url="http://ok1.com/1", fuente="ok1")])
    ok2 = _mock_scraper("ok2", [_raw(url="http://ok2.com/1", fuente="ok2")])
    runner = ScraperRunner([falla, ok1, ok2], _session_factory, max_workers=3)
    stats_list = runner.run()
    falla_stats = next(s for s in stats_list if s.fuente == "falla")
    assert falla_stats == ScrapeStats(
        fuente="falla", guardadas=0, duplicadas=0, invalidas=0, error="RuntimeError: boom"
    )
    assert all(
        s.guardadas == 1 for s in stats_list if s.fuente in {"ok1", "ok2"}
    )


def test_scraper_que_falla_queda_identificado_con_su_error(patched_repo):
    patched_repo(_mock_repo([GuardarResult.GUARDADA]))
    ok = _mock_scraper("bien", [_raw()])
    roto = _mock_scraper("roto", [], raises=RuntimeError("GET falló tras 3 reintentos: https://x"))

    stats = {s.fuente: s for s in ScraperRunner([ok, roto], _session_factory).run()}

    assert stats["roto"].error == "RuntimeError: GET falló tras 3 reintentos: https://x"
    assert stats["bien"].error is None
    assert stats["bien"].guardadas == 1


def test_si_el_scraper_falla_a_mitad_se_confirma_lo_ya_guardado(patched_repo):
    """Un corte de red al final de un backfill no debe descartar lo recorrido."""
    patched_repo(_mock_repo([GuardarResult.GUARDADA, GuardarResult.GUARDADA]))
    session = MagicMock()

    def scrape(repo=None):
        yield _raw(url="http://x.com/1")
        yield _raw(url="http://x.com/2")
        raise RuntimeError("Connection aborted")

    scraper = _mock_scraper("s", [])
    scraper.scrape.side_effect = scrape

    class _Ctx:
        def __enter__(self):
            return session

        def __exit__(self, *exc):
            return False

    [stats] = ScraperRunner([scraper], lambda: _Ctx()).run()

    assert stats.guardadas == 2
    assert stats.error == "RuntimeError: Connection aborted"
    session.commit.assert_called_once()

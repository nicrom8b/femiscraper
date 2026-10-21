import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from unittest.mock import patch

from femiscraper.config import settings


def _run_cli(*argv):
    from femiscraper.main import main

    out = io.StringIO()
    err = io.StringIO()
    code = 0
    with patch.object(sys, "argv", ["femiscraper", *argv]):
        try:
            with redirect_stdout(out), redirect_stderr(err):
                main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue(), err.getvalue()


@patch("femiscraper.main.ScraperRunner")
def test_scrape_desde_construye_ventana_sin_alterar_limite(mock_runner):
    mock_runner.return_value.run.return_value = []
    code, _, _ = _run_cli("scrape", "--fuente", "jujuyaldia", "--desde", "2021-01-01")

    assert code == 0
    [scraper] = mock_runner.call_args.args[0]
    assert scraper.fecha_desde == date(2021, 1, 1)
    assert scraper.fecha_limite == settings.FECHA_LIMITE
    assert scraper.piso == date(2021, 1, 1)


@patch("femiscraper.main.ScraperRunner")
def test_scrape_hasta_acota_ventana(mock_runner):
    mock_runner.return_value.run.return_value = []
    _run_cli("scrape", "--fuente", "pregon", "--desde", "2021-01-01", "--hasta", "2021-12-31")

    [scraper] = mock_runner.call_args.args[0]
    assert scraper.fecha_desde == date(2021, 1, 1)
    assert scraper.fecha_hasta == date(2021, 12, 31)


@patch("femiscraper.main.ScraperRunner")
def test_scrape_sin_flags_usa_fecha_limite(mock_runner):
    mock_runner.return_value.run.return_value = []
    _run_cli("scrape", "--fuente", "jujuyaldia")

    [scraper] = mock_runner.call_args.args[0]
    assert scraper.fecha_desde is None
    assert scraper.fecha_hasta is None
    assert scraper.piso == settings.FECHA_LIMITE

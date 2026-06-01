import io
import sys
from contextlib import redirect_stderr, redirect_stdout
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


def test_mcp_serve_help_imprime_opciones() -> None:
    code, out, _ = _run_cli("mcp-serve", "--help")

    assert code == 0
    assert "--host" in out
    assert "--port" in out
    assert "--model" in out


@patch("uvicorn.run")
def test_mcp_serve_flags_se_pasan_a_uvicorn(mock_run) -> None:
    code, _, _ = _run_cli(
        "mcp-serve",
        "--host",
        "127.0.0.1",
        "--port",
        "9000",
        "--model",
        settings.EMBEDDING_MODEL,
    )

    assert code == 0
    _, kwargs = mock_run.call_args
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 9000
    assert kwargs["lifespan"] == "on"

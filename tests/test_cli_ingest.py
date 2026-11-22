import io
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

import pytest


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


def test_ingest_help_imprime_opciones() -> None:
    code, out, _ = _run_cli("ingest", "--help")

    assert code == 0
    assert "--retries" in out
    assert "--backoff-base" in out
    assert "--model" in out
    assert "--batch-size" in out
    assert "--classifier-model" in out


def test_ingest_pipeline_ok_sale_codigo_cero() -> None:
    from femiscraper.ingest import IngestStats, StageResult

    fake_stats = IngestStats(
        stages=[
            StageResult(nombre="scrape", ok=True, intentos=1, duracion_s=1.0, detalle={"guardadas": 1}),
            StageResult(nombre="classify", ok=True, intentos=1, duracion_s=1.0, detalle={"clasificadas": 1}),
            StageResult(nombre="embed", ok=True, intentos=1, duracion_s=1.0, detalle={"embebidas": 1}),
            StageResult(nombre="extraer", ok=True, intentos=1, duracion_s=1.0, detalle={"total": 5, "abstenciones": 1}),
        ],
        skipped=False,
        duracion_total_s=4.0,
    )
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats

    with patch("femiscraper.main.IngestPipeline", return_value=mock_pipeline):
        code, out, _ = _run_cli("ingest")

    assert code == 0
    assert "TOTAL:" in out


def test_ingest_pipeline_incluye_stage_extraer() -> None:
    """El orquestador ingest construye 4 stages: scrape, classify, embed, extraer."""
    from femiscraper.main import cmd_ingest

    class _Args:
        model = None
        classifier_model = "models/classifier.joblib"
        batch_size = 256
        retries = 1
        backoff_base = 30.0

    with patch("femiscraper.main.IngestPipeline") as mock_cls:
        from femiscraper.ingest import IngestStats

        run_result = IngestStats(stages=[], skipped=False, duracion_total_s=0.0)
        mock_cls.return_value.run.return_value = run_result
        with pytest.raises(SystemExit):
            cmd_ingest(_Args())
        stages = [nombre for nombre, _ in mock_cls.call_args.args[0]]

    assert stages == ["scrape", "classify", "embed", "extraer"]


def test_ingest_pipeline_fallo_sale_codigo_uno() -> None:
    from femiscraper.ingest import IngestStats, StageResult

    fake_stats = IngestStats(
        stages=[
            StageResult(nombre="scrape", ok=False, intentos=2, duracion_s=1.0, detalle={}),
        ],
        skipped=False,
        duracion_total_s=1.0,
    )
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats

    with patch("femiscraper.main.IngestPipeline", return_value=mock_pipeline):
        code, out, _ = _run_cli("ingest")

    assert code == 1
    assert "FALLO" in out


def test_ingest_skipped_sale_codigo_cero() -> None:
    from femiscraper.ingest import IngestStats

    fake_stats = IngestStats(stages=[], skipped=True, duracion_total_s=0.0)
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats

    with patch("femiscraper.main.IngestPipeline", return_value=mock_pipeline):
        code, out, _ = _run_cli("ingest")

    assert code == 0


def test_ingest_flags_se_pasan_al_pipeline() -> None:
    from femiscraper.ingest import IngestStats

    fake_stats = IngestStats(stages=[], skipped=True, duracion_total_s=0.0)
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats

    with patch("femiscraper.main.IngestPipeline", return_value=mock_pipeline) as mock_pipeline_cls:
        _run_cli("ingest", "--retries", "3", "--backoff-base", "10")

    _, kwargs = mock_pipeline_cls.call_args
    assert kwargs.get("retries") == 3
    assert kwargs.get("backoff_base") == 10.0


def test_ingest_stage_embed_commitea_la_sesion() -> None:
    from femiscraper.embeddings.pipeline import PipelineStats
    from femiscraper.main import _ingest_stage_embed

    mock_session = MagicMock()
    mock_session.__enter__ = MagicMock(return_value=mock_session)
    mock_session.__exit__ = MagicMock(return_value=False)

    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = PipelineStats(procesadas=5, fallidas=0, skipped=0, duracion_seg=0.1, modelo="fake")

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main._resolve_embedder", return_value=MagicMock()), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline):
        detalle = _ingest_stage_embed("intfloat/multilingual-e5-base")

    assert detalle == {"embebidas": 5, "fallidas": 0}
    mock_session.commit.assert_called_once()


def test_ingest_stage_extraer_sin_key_degrada() -> None:
    from femiscraper.main import _ingest_stage_extraer

    with patch("femiscraper.main.settings") as mock_cfg:
        mock_cfg.OPENCODE_GO_API_KEY = None
        detalle = _ingest_stage_extraer()

    assert detalle == {"skipped_sin_key": 1}


def test_ingest_stage_extraer_con_key_resume() -> None:
    from femiscraper.main import _ingest_stage_extraer

    mock_session = MagicMock()
    mock_session.__enter__ = MagicMock(return_value=mock_session)
    mock_session.__exit__ = MagicMock(return_value=False)

    with patch("femiscraper.main.settings") as mock_cfg, \
         patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.llm.batch.extraer_pendientes",
               return_value={"total": 7, "no_aplica": 1, "abstenciones": 2,
                             "errores": 0, "con_ufem": 3}):
        mock_cfg.OPENCODE_GO_API_KEY = "sk-test"
        detalle = _ingest_stage_extraer()

    assert detalle == {
        "total": 7, "no_aplica": 1, "abstenciones": 2,
        "errores_llm": 0, "con_ufem": 3,
    }


def test_ingest_stage_extraer_reporta_no_aplica(monkeypatch) -> None:
    """El resumen diario tiene que mostrar los rechazos de la capa 2.

    Es la señal de cuántos falsos positivos deja pasar la capa 1.
    """
    from femiscraper.main import _ingest_stage_extraer

    monkeypatch.setattr(
        "femiscraper.main.settings.OPENCODE_GO_API_KEY", "sk-test"
    )
    monkeypatch.setattr(
        "femiscraper.llm.batch.extraer_pendientes",
        lambda *a, **k: {
            "total": 5,
            "por_tipo_caso": {"contexto": 3},
            "no_aplica": 1,
            "abstenciones": 1,
            "con_ufem": 0,
            "errores": 0,
        },
    )
    detalle = _ingest_stage_extraer()
    assert detalle["no_aplica"] == 1
    assert detalle["abstenciones"] == 1


def test_extraer_falla_si_erraron_todas_las_noticias() -> None:
    """Una capa 2 100% caida no puede reportarse como `ok`.

    El 2026-09-07 OpenCode Go empezo a exigir el header `x-opencode-session` y
    todas las llamadas empezaron a fallar. El stage seguia devolviendo `ok`
    porque contaba los errores sin fallar, asi que el resumen del ingest decia
    `TOTAL: ok` mientras la cola de la capa 2 crecia sola. Dos dias sin que se
    notara. Si no proceso ninguna y erraron todas, es una falla sistemica
    (proveedor, credencial, contrato) y tiene que verse como FALLO.
    """
    from femiscraper.main import _ingest_stage_extraer

    resumen = {"total": 0, "no_aplica": 0, "abstenciones": 0, "errores": 22, "con_ufem": 0}
    with patch("femiscraper.llm.batch.extraer_pendientes", return_value=resumen), \
         patch("femiscraper.main.settings") as mock_settings, \
         patch("femiscraper.main.SessionLocal"):
        mock_settings.OPENCODE_GO_API_KEY = "sk-test"
        with pytest.raises(RuntimeError, match="22"):
            _ingest_stage_extraer()


def test_extraer_no_falla_si_hubo_errores_parciales() -> None:
    """Un puñado de noticias problematicas no puede tumbar la ingesta entera."""
    from femiscraper.main import _ingest_stage_extraer

    resumen = {"total": 40, "no_aplica": 10, "abstenciones": 1, "errores": 2, "con_ufem": 8}
    with patch("femiscraper.llm.batch.extraer_pendientes", return_value=resumen), \
         patch("femiscraper.main.settings") as mock_settings, \
         patch("femiscraper.main.SessionLocal"):
        mock_settings.OPENCODE_GO_API_KEY = "sk-test"
        detalle = _ingest_stage_extraer()
    assert detalle["total"] == 40
    assert detalle["errores_llm"] == 2


def test_extraer_sin_cola_no_falla() -> None:
    """Cero pendientes y cero errores es el caso normal entre corridas."""
    from femiscraper.main import _ingest_stage_extraer

    resumen = {"total": 0, "no_aplica": 0, "abstenciones": 0, "errores": 0, "con_ufem": 0}
    with patch("femiscraper.llm.batch.extraer_pendientes", return_value=resumen), \
         patch("femiscraper.main.settings") as mock_settings, \
         patch("femiscraper.main.SessionLocal"):
        mock_settings.OPENCODE_GO_API_KEY = "sk-test"
        detalle = _ingest_stage_extraer()
    assert detalle["total"] == 0

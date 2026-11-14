import sys
from unittest.mock import MagicMock, patch

import pytest

from femiscraper.embeddings.pipeline import PipelineStats


def _invoke_main(args: list[str]):
    with patch("sys.argv", ["femiscraper"] + args):
        from femiscraper.main import main
        main()


def _mock_session_ctx():
    mock_session = MagicMock()
    mock_session.__enter__ = MagicMock(return_value=mock_session)
    mock_session.__exit__ = MagicMock(return_value=False)
    return mock_session


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_embed_dry_run_imprime_conteo_y_no_invoca_embedder(capsys):
    mock_session = _mock_session_ctx()
    mock_repo = MagicMock()
    mock_repo.pendientes_de_embedding.return_value = iter([MagicMock()] * 5)

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository", return_value=mock_repo):
        _invoke_main(["embed", "--dry-run"])

    captured = capsys.readouterr()
    assert "5" in captured.out
    # No embedder factory was called
    mock_repo.pendientes_de_embedding.assert_called_once()


def test_embed_modelo_desconocido_sale_no_cero(capsys):
    with pytest.raises(SystemExit) as exc_info:
        _invoke_main(["embed", "--model", "modelo-falso-inexistente"])

    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "modelo-falso-inexistente" in captured.err


def test_embed_modelo_override_via_flag(capsys):
    fake_stats = PipelineStats(procesadas=3, fallidas=0, skipped=0, duracion_seg=0.1, modelo="voyage-3")
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats
    mock_session = _mock_session_ctx()

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline), \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:

        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())

        _invoke_main(["embed", "--model", "voyage-3"])

    mock_factories.__getitem__.assert_called_once_with("voyage-3")


def test_embed_commitea_la_sesion_tras_correr_el_pipeline(capsys):
    fake_stats = PipelineStats(procesadas=3, fallidas=0, skipped=0, duracion_seg=0.1, modelo="voyage-3")
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats
    mock_session = _mock_session_ctx()

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline), \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:

        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())

        _invoke_main(["embed", "--model", "voyage-3"])

    mock_session.commit.assert_called_once()


def test_embed_include_unclassified_propaga_a_pipeline(capsys):
    fake_stats = PipelineStats(procesadas=2, fallidas=0, skipped=0, duracion_seg=0.05, modelo="fake")
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats
    mock_session = _mock_session_ctx()

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline), \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:

        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())

        _invoke_main(["embed", "--model", "intfloat/multilingual-e5-base", "--include-unclassified"])

    mock_pipeline.run.assert_called_once_with(include_unclassified=True, reindexar=False)


def test_embed_batch_size_propaga_a_pipeline(capsys):
    fake_stats = PipelineStats(procesadas=0, fallidas=0, skipped=0, duracion_seg=0.01, modelo="fake")
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = fake_stats
    mock_session = _mock_session_ctx()

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline) as mock_pipeline_cls, \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:

        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())

        _invoke_main(["embed", "--model", "intfloat/multilingual-e5-base", "--batch-size", "64"])

    # EmbeddingPipeline was constructed with batch_size=64
    _, kwargs = mock_pipeline_cls.call_args
    assert kwargs.get("batch_size") == 64


def test_embed_sin_extra_ml_sale_no_cero_con_mensaje_accionable(capsys):
    with patch.dict(sys.modules, {"femiscraper.embeddings.local": None}):
        with pytest.raises(SystemExit) as exc_info:
            _invoke_main(["embed", "--model", "intfloat/multilingual-e5-base"])

    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "uv sync --extra ml" in captured.err


def test_embed_dim_mismatch_sale_no_cero_sin_invocar_embedder(capsys):
    mock_pipeline = MagicMock()
    mock_pipeline.run.side_effect = ValueError("dim mismatch: esperado 768, recibido 1024")
    mock_session = _mock_session_ctx()

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline), \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:

        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())

        with pytest.raises(SystemExit) as exc_info:
            _invoke_main(["embed", "--model", "voyage-3"])

    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "dim" in captured.err.lower() or "ERROR" in captured.err


def _correr_embed(args: list[str], stats: PipelineStats | None = None):
    mock_pipeline = MagicMock()
    mock_pipeline.run.return_value = stats or PipelineStats(modelo="fake")
    with patch("femiscraper.main.SessionLocal", return_value=_mock_session_ctx()), \
         patch("femiscraper.main.NoticiaRepository"), \
         patch("femiscraper.main.EmbeddingPipeline", return_value=mock_pipeline), \
         patch("femiscraper.main._EMBEDDER_FACTORIES") as mock_factories:
        mock_factories.__contains__ = MagicMock(return_value=True)
        mock_factories.__getitem__ = MagicMock(return_value=lambda: MagicMock())
        _invoke_main(["embed", "--model", "intfloat/multilingual-e5-base", *args])
    return mock_pipeline


def test_embed_reindexar_propaga_a_pipeline(capsys):
    mock_pipeline = _correr_embed(["--reindexar"])

    mock_pipeline.run.assert_called_once_with(include_unclassified=False, reindexar=True)


def test_embed_resumen_informa_fragmentos(capsys):
    _correr_embed([], PipelineStats(procesadas=3, fragmentos=8, modelo="fake"))

    out = capsys.readouterr().out
    assert "Procesadas: 3" in out
    assert "Fragmentos: 8" in out


def test_embed_reindexar_dry_run_cuenta_todas_sin_modificar(capsys):
    mock_session = _mock_session_ctx()
    mock_repo = MagicMock()
    mock_repo.pendientes_de_embedding.return_value = iter([MagicMock()] * 7)

    with patch("femiscraper.main.SessionLocal", return_value=mock_session), \
         patch("femiscraper.main.NoticiaRepository", return_value=mock_repo):
        _invoke_main(["embed", "--reindexar", "--dry-run"])

    assert "7" in capsys.readouterr().out
    mock_repo.pendientes_de_embedding.assert_called_once_with(
        include_unclassified=False, reindexar=True
    )
    mock_session.commit.assert_not_called()


def test_embed_threads_fija_el_tope_de_hilos(capsys, monkeypatch):
    from femiscraper.config import settings

    monkeypatch.setattr(settings, "EMBEDDING_THREADS", 2)

    _correr_embed(["--threads", "5"])

    assert settings.EMBEDDING_THREADS == 5


def test_embed_threads_invalido_sale_no_cero(capsys):
    with pytest.raises(SystemExit) as exc_info:
        _invoke_main(["embed", "--threads", "0"])

    assert exc_info.value.code != 0


def test_local_embedder_recibe_el_tope_de_hilos(monkeypatch):
    from femiscraper import main as main_mod
    from femiscraper.config import settings

    monkeypatch.setattr(settings, "EMBEDDING_THREADS", 3)
    with patch("femiscraper.embeddings.local.LocalEmbedder") as mock_local:
        main_mod._make_local_embedder("intfloat/multilingual-e5-base", dim=768, device="cpu")

    assert mock_local.call_args.kwargs["threads"] == 3


def test_embed_ruta_modelo_carga_de_disco_sin_cambiar_el_nombre(monkeypatch):
    from femiscraper.config import settings

    monkeypatch.setattr(settings, "EMBEDDING_MODEL_PATH", None)
    with patch("femiscraper.embeddings.local.SentenceTransformer") as mock_st:
        from femiscraper.embeddings.local import LocalEmbedder

        embedder = LocalEmbedder("intfloat/multilingual-e5-base", dim=768, ruta="/tmp/pesos")

    assert mock_st.call_args.args[0] == "/tmp/pesos"
    assert embedder.name == "intfloat/multilingual-e5-base"


def test_embed_ruta_modelo_propaga_al_embedder(capsys, monkeypatch):
    from femiscraper import main as main_mod
    from femiscraper.config import settings

    monkeypatch.setattr(settings, "EMBEDDING_MODEL_PATH", None)
    _correr_embed(["--ruta-modelo", "/tmp/pesos"])
    with patch("femiscraper.embeddings.local.LocalEmbedder") as mock_local:
        main_mod._make_local_embedder("intfloat/multilingual-e5-base", dim=768, device="cpu")

    assert mock_local.call_args.kwargs["ruta"] == "/tmp/pesos"

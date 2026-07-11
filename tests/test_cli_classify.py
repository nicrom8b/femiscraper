from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestCmdClassify:
    def test_dry_run_no_persiste(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        from femiscraper.main import cmd_classify
        import argparse

        mock_repo = MagicMock()
        mock_repo.sin_clasificar.return_value = iter([MagicMock(), MagicMock()])

        with patch("femiscraper.main.SessionLocal"), \
             patch("femiscraper.main.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.predictor.Predictor"):
            args = argparse.Namespace(
                model=str(tmp_path / "clf.joblib"),
                batch_size=256,
                dry_run=True,
            )
            cmd_classify(args)

        mock_repo.actualizar_clasificacion.assert_not_called()
        captured = capsys.readouterr()
        assert "2" in captured.out

    def test_modelo_no_existe_sale_no_cero(self, tmp_path: Path) -> None:
        from femiscraper.main import cmd_classify
        import argparse

        with patch("femiscraper.main.SessionLocal"), \
             patch("femiscraper.main.NoticiaRepository"):
            args = argparse.Namespace(
                model=str(tmp_path / "no_existe.joblib"),
                batch_size=256,
                dry_run=False,
            )
            with pytest.raises(SystemExit, match="1"):
                cmd_classify(args)

    def test_persiste_clase_y_score(self, tmp_path: Path) -> None:
        from femiscraper.main import cmd_classify
        import argparse

        mock_noticia = MagicMock()
        mock_noticia.titulo = "Test"
        mock_noticia.contenido = "Test contenido"
        mock_noticia.id = 1

        mock_repo = MagicMock()
        mock_repo.sin_clasificar.return_value = iter([mock_noticia])

        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict.return_value = [("femicidio", 0.95)]

        with patch("femiscraper.main.SessionLocal"), \
             patch("femiscraper.main.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.batch.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.batch.Predictor", return_value=mock_predictor_instance):
            args = argparse.Namespace(
                model=str(tmp_path / "clf.joblib"),
                batch_size=256,
                dry_run=False,
            )
            cmd_classify(args)

        mock_repo.actualizar_clasificacion.assert_called_once_with(1, "femicidio", 0.95)

    def test_batch_size_respetado(self, tmp_path: Path) -> None:
        from femiscraper.classifier.batch import _flush_batch

        mock_predictor = MagicMock()
        mock_predictor.predict.return_value = [("irrelevante", 0.9)] * 2

        mock_repo = MagicMock()
        total_por_clase: dict[str, int] = {}

        batch = [MagicMock(titulo="A", contenido="B"), MagicMock(titulo="C", contenido="D")]
        _flush_batch(mock_predictor, mock_repo, batch, total_por_clase)

        mock_predictor.predict.assert_called_once()
        assert mock_repo.actualizar_clasificacion.call_count == 2
        assert total_por_clase == {"irrelevante": 2}

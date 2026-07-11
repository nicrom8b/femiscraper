from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestClassifyPending:
    def test_clasifica_sin_clasificar_y_devuelve_counts(self, tmp_path: Path) -> None:
        from femiscraper.classifier.batch import classify_pending

        mock_noticia = MagicMock()
        mock_noticia.titulo = "Test"
        mock_noticia.contenido = "Test contenido"
        mock_noticia.id = 1

        mock_session = MagicMock()
        mock_repo = MagicMock()
        mock_repo.sin_clasificar.return_value = iter([mock_noticia])

        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict.return_value = [("femicidio", 0.95)]

        with patch("femiscraper.classifier.batch.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.batch.Predictor", return_value=mock_predictor_instance):
            counts = classify_pending(mock_session, tmp_path / "clf.joblib", batch_size=256)

        mock_repo.actualizar_clasificacion.assert_called_once_with(1, "femicidio", 0.95)
        mock_session.commit.assert_called_once()
        assert counts == {"femicidio": 1}

    def test_batch_size_respetado(self, tmp_path: Path) -> None:
        from femiscraper.classifier.batch import classify_pending

        noticias = [MagicMock(titulo="A", contenido="B", id=i) for i in range(3)]

        mock_session = MagicMock()
        mock_repo = MagicMock()
        mock_repo.sin_clasificar.return_value = iter(noticias)

        mock_predictor_instance = MagicMock()
        mock_predictor_instance.predict.side_effect = lambda textos: [("irrelevante", 0.9)] * len(textos)

        with patch("femiscraper.classifier.batch.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.batch.Predictor", return_value=mock_predictor_instance):
            counts = classify_pending(mock_session, tmp_path / "clf.joblib", batch_size=2)

        assert mock_predictor_instance.predict.call_count == 2
        assert counts == {"irrelevante": 3}

    def test_sin_pendientes_no_falla(self, tmp_path: Path) -> None:
        from femiscraper.classifier.batch import classify_pending

        mock_session = MagicMock()
        mock_repo = MagicMock()
        mock_repo.sin_clasificar.return_value = iter([])

        with patch("femiscraper.classifier.batch.NoticiaRepository", return_value=mock_repo), \
             patch("femiscraper.classifier.batch.Predictor"):
            counts = classify_pending(mock_session, tmp_path / "clf.joblib", batch_size=256)

        assert counts == {}
        mock_session.commit.assert_called_once()

    def test_modelo_no_existe_propaga_filenotfounderror(self, tmp_path: Path) -> None:
        from femiscraper.classifier.batch import classify_pending

        mock_session = MagicMock()
        with pytest.raises(FileNotFoundError):
            classify_pending(mock_session, tmp_path / "no_existe.joblib", batch_size=256)

from __future__ import annotations

from pathlib import Path

import pytest

from femiscraper.classifier.trainer import ClassifierTrainer


@pytest.fixture
def trainer(synthetic_csv: Path) -> ClassifierTrainer:
    return ClassifierTrainer(synthetic_csv)


class TestLoadDataset:
    def test_returns_correct_number_of_rows(self, trainer: ClassifierTrainer) -> None:
        X, y = trainer.load_dataset()
        assert len(X) == 50
        assert len(y) == 50

    def test_clases_correctas(self, trainer: ClassifierTrainer) -> None:
        _, y = trainer.load_dataset()
        assert set(y) == {"femicidio", "tentativa", "irrelevante"}

    def test_features_no_vacias(self, trainer: ClassifierTrainer) -> None:
        X, _ = trainer.load_dataset()
        assert all(len(x) > 0 for x in X)


class TestBuildPipeline:
    def test_tiene_tfidf_y_lr(self, trainer: ClassifierTrainer) -> None:
        pipeline = trainer.build_pipeline()
        step_names = [name for name, _ in pipeline.steps]
        assert "tfidf" in step_names
        assert "clf" in step_names


class TestEvaluate:
    def test_retorna_metricas_esperadas(self, trainer: ClassifierTrainer) -> None:
        pipeline = trainer.build_pipeline()
        X, y = trainer.load_dataset()
        metrics = trainer.evaluate(pipeline, X, y, cv=3)
        assert "f1_macro" in metrics
        assert "precision_macro" in metrics
        assert "recall_macro" in metrics
        assert 0.0 <= metrics["f1_macro"] <= 1.0

    def test_metricas_per_fold(self, trainer: ClassifierTrainer) -> None:
        pipeline = trainer.build_pipeline()
        X, y = trainer.load_dataset()
        metrics = trainer.evaluate(pipeline, X, y, cv=3)
        assert len(metrics["f1_macro_per_fold"]) == 3


class TestTrain:
    def test_guarda_archivo_joblib(
        self, trainer: ClassifierTrainer, tmp_path: Path
    ) -> None:
        output = tmp_path / "clf.joblib"
        trainer.train(output)
        assert output.exists()

    def test_metricas_f1_mayor_cero(
        self, trainer: ClassifierTrainer, tmp_path: Path
    ) -> None:
        output = tmp_path / "clf.joblib"
        metrics = trainer.train(output)
        assert metrics["f1_macro"] > 0.0

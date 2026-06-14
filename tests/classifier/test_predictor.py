from __future__ import annotations

from pathlib import Path

import pytest

from femiscraper.classifier.predictor import Predictor
from femiscraper.classifier.trainer import ClassifierTrainer


@pytest.fixture
def trained_model(tmp_path: Path, synthetic_csv: Path) -> Path:
    output = tmp_path / "clf.joblib"
    trainer = ClassifierTrainer(synthetic_csv)
    trainer.train(output)
    return output


@pytest.fixture
def predictor(trained_model: Path) -> Predictor:
    return Predictor(trained_model)


class TestPredict:
    def test_retorna_clase_valida(self, predictor: Predictor) -> None:
        results = predictor.predict(["femicidio en Jujuy"])
        assert len(results) == 1
        clase, score = results[0]
        assert clase in {"femicidio", "tentativa", "irrelevante"}

    def test_score_entre_0_y_1(self, predictor: Predictor) -> None:
        results = predictor.predict(["femicidio en Jujuy"])
        _, score = results[0]
        assert 0.0 <= score <= 1.0

    def test_lista_vacia_retorna_lista_vacia(self, predictor: Predictor) -> None:
        results = predictor.predict([])
        assert results == []

    def test_batch_misma_longitud(self, predictor: Predictor) -> None:
        textos = ["femicidio", "tentativa", "irrelevante"]
        results = predictor.predict(textos)
        assert len(results) == 3

    def test_modelo_no_existe_lanza_error(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="femiscraper train"):
            Predictor(tmp_path / "no_existe.joblib")

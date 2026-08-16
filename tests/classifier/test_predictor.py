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


class TestUmbralBinario:
    @pytest.fixture
    def binary_model(self, tmp_path: Path) -> Path:
        import csv

        csv_path = tmp_path / "binario.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["titulo", "contenido", "Clasificador Binario"])
            writer.writeheader()
            for i in range(40):
                writer.writerow({
                    "titulo": f"Femicidio caso {i}",
                    "contenido": "mujer asesinada por su pareja violencia de género",
                    "Clasificador Binario": "relevante",
                })
                writer.writerow({
                    "titulo": f"Robo caso {i}",
                    "contenido": "detuvieron a un ladrón en un comercio del centro",
                    "Clasificador Binario": "irrelevante",
                })
        output = tmp_path / "clf_binario.joblib"
        ClassifierTrainer(csv_path, label_col="Clasificador Binario").train(output)
        return output

    def test_umbral_bajo_predice_mas_relevantes(self, binary_model: Path) -> None:
        texto_ambiguo = ["mujer encontrada en circunstancias dudosas"]
        estricto = Predictor(binary_model, umbral_relevante=0.99)
        laxo = Predictor(binary_model, umbral_relevante=0.01)
        assert laxo.predict(texto_ambiguo)[0][0] == "relevante"
        assert estricto.predict(texto_ambiguo)[0][0] == "irrelevante"

    def test_umbral_none_usa_argmax(self, binary_model: Path) -> None:
        predictor = Predictor(binary_model, umbral_relevante=None)
        clase, score = predictor.predict(["mujer asesinada por su pareja"])[0]
        assert clase in {"relevante", "irrelevante"}
        assert 0.0 <= score <= 1.0

    def test_default_aplica_umbral_0_45(self, binary_model: Path) -> None:
        predictor = Predictor(binary_model)
        assert predictor._umbral_relevante == 0.45

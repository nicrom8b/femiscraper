from __future__ import annotations

import csv
from pathlib import Path

import joblib
import pytest
from sklearn.pipeline import Pipeline

from femiscraper.classifier.subclassifier import Subclassifier, SubclassifierTrainer

CLASES_VALIDAS = {"femicidio", "tentativa", "contexto"}


@pytest.fixture
def synthetic_tipo_caso_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "dataset_tipo_caso.csv"
    labels = (
        ["femicidio"] * 10 + ["tentativa"] * 10 + ["contexto"] * 10
    )
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["titulo", "contenido", "tipo_caso"]
        )
        writer.writeheader()
        for i in range(len(labels)):
            texto = "mujer asesinada por su pareja" if labels[i] == "femicidio" else (
                "la victima sobrevivio al ataque" if labels[i] == "tentativa" else (
                    "marcha Ni Una Menos y debate legislativo"
                )
            )
            writer.writerow({
                "titulo": f"Noticia {i}",
                "contenido": f"{texto} con detalles del hecho en Jujuy",
                "tipo_caso": labels[i],
            })
    return csv_path


def test_load_dataset_carga_las_tres_clases(synthetic_tipo_caso_csv):
    trainer = SubclassifierTrainer(synthetic_tipo_caso_csv)
    X, y = trainer.load_dataset()
    assert len(X) == 30
    assert set(y) == CLASES_VALIDAS
    assert all("detalles del hecho en Jujuy" in t for t in X)


def test_build_pipeline_tiene_tfidf_y_lr():
    trainer = SubclassifierTrainer("/nonexistent.csv")
    pipeline = trainer.build_pipeline()
    assert isinstance(pipeline, Pipeline)
    assert "tfidf" in pipeline.named_steps
    assert "clf" in pipeline.named_steps


def test_train_persiste_joblib(synthetic_tipo_caso_csv, tmp_path):
    trainer = SubclassifierTrainer(synthetic_tipo_caso_csv)
    output = tmp_path / "subclassifier.joblib"
    trainer.train(output)
    assert output.exists()
    modelo = joblib.load(output)
    assert isinstance(modelo, Pipeline)


def test_dataset_sin_una_clase_levanta_error_nombrando_la_clase(tmp_path):
    csv_path = tmp_path / "incompleto.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["titulo", "contenido", "tipo_caso"]
        )
        writer.writeheader()
        for i in range(10):
            writer.writerow({
                "titulo": f"Noticia {i}",
                "contenido": "contenido de prueba",
                "tipo_caso": "femicidio" if i % 2 else "contexto",
            })
    trainer = SubclassifierTrainer(csv_path)
    with pytest.raises(ValueError, match="tentativa"):
        trainer.load_dataset()


def test_dataset_con_clase_fuera_del_enum_levanta_error(tmp_path):
    csv_path = tmp_path / "invalida.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["titulo", "contenido", "tipo_caso"]
        )
        writer.writeheader()
        for i in range(15):
            clase = ["femicidio", "tentativa", "contexto", "otra"][i % 4]
            writer.writerow({
                "titulo": f"Noticia {i}",
                "contenido": "contenido de prueba",
                "tipo_caso": clase,
            })
    trainer = SubclassifierTrainer(csv_path)
    with pytest.raises(ValueError, match="otra"):
        trainer.load_dataset()


# --- Subclassifier con abstención ---


@pytest.fixture
def subclassifier_model(tmp_path, synthetic_tipo_caso_csv):
    output = tmp_path / "subclassifier.joblib"
    SubclassifierTrainer(synthetic_tipo_caso_csv).train(output)
    return output


def test_predict_asigna_clase_cuando_probabilidad_alcanza_umbral(
    subclassifier_model, tmp_path
):
    clf = Subclassifier(subclassifier_model, umbral=0.0)
    texto_femicidio = ["una mujer fue asesinada por su pareja en Jujuy"]
    resultado, score = clf.predict(texto_femicidio)[0]
    assert resultado in CLASES_VALIDAS
    assert resultado is not None
    assert 0.0 <= score <= 1.0


def test_predict_abstiene_cuando_probabilidad_no_alcanza_umbral(
    subclassifier_model, tmp_path
):
    clf = Subclassifier(subclassifier_model, umbral=0.99)
    texto = ["contenido de prueba sin senal clara de ninguna clase"]
    resultado, score = clf.predict([texto[0]])[0]
    assert resultado is None
    assert 0.0 <= score <= 1.0


def test_predict_umbral_cero_hace_argmax(subclassifier_model, tmp_path):
    clf = Subclassifier(subclassifier_model, umbral=0.0)
    resultados = clf.predict(["una mujer fue asesinada", "marcha Ni Una Menos"])
    assert len(resultados) == 2
    for clase, score in resultados:
        assert clase in CLASES_VALIDAS
        assert 0.0 <= score <= 1.0


def test_predict_lista_vacia_retorna_vacia(subclassifier_model, tmp_path):
    clf = Subclassifier(subclassifier_model, umbral=0.0)
    assert clf.predict([]) == []


def test_predictor_modelo_no_existe_lanza_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="tipo-caso"):
        Subclassifier(tmp_path / "no-existe.joblib")
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest
from sklearn.model_selection import StratifiedKFold

from femiscraper.classifier.evaluacion_tipo_caso import (
    calibracion_umbral_piso,
    evaluacion_cv_subclasificador,
    probas_oof_sub,
)
from femiscraper.classifier.subclassifier import SubclassifierTrainer

CLASES = ("femicidio", "tentativa", "contexto")


@pytest.fixture
def sep_csv(tmp_path: Path) -> Path:
    """Dataset sintético con vocabulario disjunto por clase (fácil de separar)."""
    csv_path = tmp_path / "separado.csv"
    textos = {
        "femicidio": "mujer asesinada por su pareja hallada sin vida cuerpo",
        "tentativa": "la victima sobrevivio al ataque quedó internada quemada",
        "contexto": "marcha Ni Una Menos ley debate legislativo política pública",
    }
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["titulo", "contenido", "tipo_caso"])
        writer.writeheader()
        i = 0
        for clase, texto in textos.items():
            for _ in range(12):
                writer.writerow({
                    "titulo": f"Noticia {i}",
                    "contenido": f"{texto} con detalles en Jujuy {i}",
                    "tipo_caso": clase,
                })
                i += 1
    return csv_path


def _build(sep_csv: Path, seed: int = 42):
    """Pipeline entrenado sobre el dataset sintético."""
    trainer = SubclassifierTrainer(sep_csv)
    X, y = trainer.load_dataset()
    rng = np.random.RandomState(seed)
    idx = rng.permutation(len(X))
    X = [X[i] for i in idx]
    y = [y[i] for i in idx]
    pipeline = trainer.build_pipeline()
    return pipeline, X, y


def test_probas_oof_retorna_dos_dimensiones_por_clase(sep_csv):
    pipeline, X, y = _build(sep_csv)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    probs, clases = probas_oof_sub(pipeline, X, y, cv)
    assert probs.shape == (len(X), 3)
    assert set(clases) == set(CLASES)


def test_evaluacion_cv_reporta_metricas_con_dispersion(sep_csv):
    pipeline, X, y = _build(sep_csv)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    res = evaluacion_cv_subclasificador(pipeline, X, y, cv, umbral=0.30)
    assert 0.0 <= res["cobertura"] <= 1.0
    assert "cobertura_std" in res
    assert res["matriz_confusion"].shape == (3, 3)
    assert set(res["clases"]) == set(CLASES)
    assert 0.0 <= res["f1_macro"] <= 1.0
    assert "f1_macro_std" in res
    for clase in CLASES:
        assert f"precision_{clase}" in res
        assert 0.0 <= res[f"precision_{clase}"] <= 1.0


def test_umbral_bajo_aumenta_cobertura(sep_csv):
    pipeline, X, y = _build(sep_csv)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    alto = evaluacion_cv_subclasificador(pipeline, X, y, cv, umbral=0.95)
    bajo = evaluacion_cv_subclasificador(pipeline, X, y, cv, umbral=0.20)
    assert bajo["cobertura"] >= alto["cobertura"]


def test_abstencion_total_con_umbral_uno(sep_csv):
    pipeline, X, y = _build(sep_csv)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    res = evaluacion_cv_subclasificador(pipeline, X, y, cv, umbral=1.01)
    assert res["cobertura"] == 0.0
    assert res["n_abstenciones"] == len(X)


def test_calibracion_umbral_elige_umbral_y_mide_fold_externo(sep_csv):
    pipeline, X, y = _build(sep_csv)
    res = calibracion_umbral_piso(
        lambda: pipeline,
        X,
        y,
        piso_precision=0.90,
        umbrales=(0.0, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90),
    )
    assert "umbrales_por_fold" in res
    assert len(res["umbrales_por_fold"]) == 5
    assert "cobertura_reportada" in res
    assert 0.0 <= res["cobertura_reportada"] <= 1.0
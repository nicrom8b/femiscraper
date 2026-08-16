from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from femiscraper.classifier.calibracion import (
    UMBRALES_BARRIDO,
    barrido_umbral,
    calibracion_anidada,
    diagnostico_binario,
    es_binario,
    mejor_umbral,
    metricas_sin_umbral,
)
from femiscraper.classifier.trainer import ClassifierTrainer

N_RELEVANTE = 40
N_IRRELEVANTE = 60


@pytest.fixture
def binary_csv(tmp_path: Path) -> Path:
    """Dataset binario sintético, parcialmente separable por vocabulario."""
    csv_path = tmp_path / "binario.csv"
    filas = []
    for i in range(N_RELEVANTE):
        filas.append({
            "titulo": f"Femicidio en Jujuy caso {i}",
            "contenido": (
                "La victima fue hallada sin vida, violencia de genero, "
                f"marcha ni una menos, expediente {i}"
            ),
            "Clasificador Binario": "relevante",
        })
    for i in range(N_IRRELEVANTE):
        filas.append({
            "titulo": f"Robo de vehiculo en la ruta {i}",
            "contenido": (
                "Personal policial secuestro mercaderia en un operativo de "
                f"transito, actuaciones {i}"
            ),
            "Clasificador Binario": "irrelevante",
        })
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["titulo", "contenido", "Clasificador Binario"]
        )
        writer.writeheader()
        writer.writerows(filas)
    return csv_path


@pytest.fixture
def dataset(binary_csv: Path) -> tuple[ClassifierTrainer, list[str], list[str]]:
    trainer = ClassifierTrainer(binary_csv, label_col="Clasificador Binario")
    X, y = trainer.load_dataset()
    return trainer, X, y


class TestEsBinario:
    def test_detecta_binario(self) -> None:
        assert es_binario(["relevante", "irrelevante", "relevante"])

    def test_rechaza_ternario(self) -> None:
        assert not es_binario(["femicidio", "tentativa", "irrelevante"])


class TestBarridoUmbral:
    def test_una_fila_por_umbral(self) -> None:
        y = ["relevante"] * 5 + ["irrelevante"] * 5
        p_rel = np.linspace(0.0, 1.0, 10)
        filas = barrido_umbral(y, p_rel)
        assert len(filas) == len(UMBRALES_BARRIDO)

    def test_recall_no_decrece_al_bajar_el_umbral(self) -> None:
        y = ["relevante"] * 5 + ["irrelevante"] * 5
        p_rel = np.linspace(0.0, 1.0, 10)
        filas = sorted(barrido_umbral(y, p_rel), key=lambda f: -f["umbral"])
        recalls = [f["recall"] for f in filas]
        assert recalls == sorted(recalls)

    def test_mejor_umbral_esta_en_el_barrido(self) -> None:
        y = ["relevante"] * 5 + ["irrelevante"] * 5
        p_rel = np.linspace(0.0, 1.0, 10)
        assert mejor_umbral(y, p_rel) in UMBRALES_BARRIDO


class TestMetricasSinUmbral:
    def test_baseline_es_la_prevalencia(self) -> None:
        y = ["relevante"] * 2 + ["irrelevante"] * 8
        p_rel = np.linspace(0.0, 1.0, 10)
        assert metricas_sin_umbral(y, p_rel)["auc_pr_baseline"] == pytest.approx(0.2)

    def test_ranking_perfecto_da_auc_maximo(self) -> None:
        y = ["irrelevante"] * 5 + ["relevante"] * 5
        p_rel = np.linspace(0.0, 1.0, 10)
        metricas = metricas_sin_umbral(y, p_rel)
        assert metricas["roc_auc"] == pytest.approx(1.0)
        assert metricas["auc_pr"] == pytest.approx(1.0)


class TestCalibracionAnidada:
    def test_un_umbral_por_fold_externo(
        self, dataset: tuple[ClassifierTrainer, list[str], list[str]]
    ) -> None:
        trainer, X, y = dataset
        resultado = calibracion_anidada(trainer.build_pipeline, X, y, n_splits_ext=3)
        assert len(resultado["umbrales_por_fold"]) == 3
        assert len(resultado["f1_relevante_anidado_per_fold"]) == 3

    def test_f1_en_rango_valido(
        self, dataset: tuple[ClassifierTrainer, list[str], list[str]]
    ) -> None:
        trainer, X, y = dataset
        resultado = calibracion_anidada(trainer.build_pipeline, X, y, n_splits_ext=3)
        assert 0.0 <= resultado["f1_relevante_anidado"] <= 1.0


class TestDiagnosticoBinario:
    def test_reporta_las_tres_dimensiones(
        self, dataset: tuple[ClassifierTrainer, list[str], list[str]]
    ) -> None:
        trainer, X, y = dataset
        diag = diagnostico_binario(trainer.build_pipeline, X, y, cv=3)
        # discriminación + barrido ingenuo + calibración honesta
        assert {"auc_pr", "roc_auc", "umbral_ingenuo", "f1_relevante_anidado"} <= set(diag)
        assert diag["n"] == N_RELEVANTE + N_IRRELEVANTE
        assert diag["n_relevante"] == N_RELEVANTE

    def test_optimismo_es_la_brecha_entre_ingenuo_y_anidado(
        self, dataset: tuple[ClassifierTrainer, list[str], list[str]]
    ) -> None:
        trainer, X, y = dataset
        diag = diagnostico_binario(trainer.build_pipeline, X, y, cv=3)
        assert diag["optimismo"] == pytest.approx(
            diag["f1_relevante_ingenuo"] - diag["f1_relevante_anidado"]
        )

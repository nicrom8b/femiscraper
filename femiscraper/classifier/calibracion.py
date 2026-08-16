"""Calibración y diagnóstico del clasificador binario.

Separa dos preguntas que el `train` original mezclaba:

1. **¿El modelo discrimina?** — métricas independientes del umbral (AUC-PR,
   ROC-AUC). No dependen de dónde se corte, miden si el ranking de
   `P(relevante)` separa las clases.
2. **¿Dónde conviene cortar?** — barrido de umbral. El barrido *ingenuo*
   (elegir el umbral que maximiza F1 sobre las mismas predicciones que después
   se reportan) es optimista: usa la evaluación para tomar la decisión. La
   versión honesta calibra el umbral en un fold **interno** y lo evalúa sobre
   un fold externo intacto (`calibracion_anidada`).

Ver F3b §9.4 (criterio del TF) y §10.2 (barrido original).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

CLASE_POSITIVA = "relevante"
CLASE_NEGATIVA = "irrelevante"

# 0.20 a 0.70 en pasos de 0.05 — cubre el rango de §10.2 con margen a ambos lados.
UMBRALES_BARRIDO: tuple[float, ...] = tuple(round(0.05 * i, 2) for i in range(4, 15))

BuildPipeline = Callable[[], Pipeline]


def es_binario(y: Sequence[str]) -> bool:
    """El esquema binario relevante/irrelevante; el ternario no se calibra."""
    return set(y) == {CLASE_POSITIVA, CLASE_NEGATIVA}


def _indice_positiva(clases: Sequence[str]) -> int:
    return list(clases).index(CLASE_POSITIVA)


def probas_oof(
    pipeline: Pipeline,
    X: Sequence[str],
    y: Sequence[str],
    cv: StratifiedKFold,
) -> np.ndarray:
    """`P(relevante)` out-of-fold para cada documento.

    Cada probabilidad la produce un modelo que no vio ese documento al entrenar.
    """
    probs = cross_val_predict(pipeline, list(X), list(y), cv=cv, method="predict_proba")
    # cross_val_predict ordena las columnas según np.unique(y) == sorted(set(y))
    return probs[:, _indice_positiva(sorted(set(y)))]


def _etiquetar(p_rel: np.ndarray, umbral: float) -> np.ndarray:
    return np.where(p_rel >= umbral, CLASE_POSITIVA, CLASE_NEGATIVA)


def _pfr(y: Sequence[str], pred: np.ndarray) -> tuple[float, float, float]:
    kw = {"pos_label": CLASE_POSITIVA, "zero_division": 0}
    return (
        float(precision_score(list(y), pred, **kw)),
        float(recall_score(list(y), pred, **kw)),
        float(f1_score(list(y), pred, **kw)),
    )


def barrido_umbral(
    y: Sequence[str],
    p_rel: np.ndarray,
    umbrales: Sequence[float] = UMBRALES_BARRIDO,
) -> list[dict]:
    """Precisión/recall/F1 de `relevante` para cada umbral candidato."""
    filas = []
    for umbral in umbrales:
        precision, recall, f1 = _pfr(y, _etiquetar(p_rel, umbral))
        filas.append({
            "umbral": float(umbral),
            "precision": precision,
            "recall": recall,
            "f1": f1,
        })
    return filas


def mejor_umbral(
    y: Sequence[str],
    p_rel: np.ndarray,
    umbrales: Sequence[float] = UMBRALES_BARRIDO,
) -> float:
    """Umbral que maximiza F1(`relevante`); desempata por recall (F3b §9.4)."""
    filas = barrido_umbral(y, p_rel, umbrales)
    return max(filas, key=lambda f: (f["f1"], f["recall"]))["umbral"]


def metricas_sin_umbral(y: Sequence[str], p_rel: np.ndarray) -> dict:
    """Capacidad de discriminación, independiente del punto de corte.

    `auc_pr_baseline` es la prevalencia de `relevante`: el AUC-PR que sacaría un
    clasificador que asigna probabilidades al azar. La distancia entre `auc_pr`
    y esa base es la señal real del modelo.
    """
    y_bin = (np.asarray(list(y)) == CLASE_POSITIVA).astype(int)
    return {
        "auc_pr": float(average_precision_score(y_bin, p_rel)),
        "roc_auc": float(roc_auc_score(y_bin, p_rel)),
        "auc_pr_baseline": float(y_bin.mean()),
    }


def calibracion_anidada(
    build_pipeline: BuildPipeline,
    X: Sequence[str],
    y: Sequence[str],
    n_splits_ext: int = 5,
    n_splits_int: int = 5,
    seed: int = 42,
    umbrales: Sequence[float] = UMBRALES_BARRIDO,
) -> dict:
    """F1(`relevante`) honesto: umbral elegido en fold interno, medido en el externo.

    En cada fold externo el umbral se calibra únicamente con los datos de
    entrenamiento de ese fold, y se aplica a un test que ningún paso del
    procedimiento vio. Elimina el sesgo optimista de elegir el corte mirando la
    métrica que se reporta.

    La dispersión de `umbrales_por_fold` es informativa por sí sola: si los cinco
    folds eligen umbrales distintos, el corte no es una constante del problema.
    """
    X_arr = np.asarray(list(X), dtype=object)
    y_arr = np.asarray(list(y))
    externo = StratifiedKFold(n_splits=n_splits_ext, shuffle=True, random_state=seed)

    umbrales_por_fold: list[float] = []
    f1_por_fold: list[float] = []
    precision_por_fold: list[float] = []
    recall_por_fold: list[float] = []

    for train_idx, test_idx in externo.split(X_arr, y_arr):
        X_tr, y_tr = list(X_arr[train_idx]), list(y_arr[train_idx])
        X_te, y_te = list(X_arr[test_idx]), list(y_arr[test_idx])

        interno = StratifiedKFold(
            n_splits=n_splits_int, shuffle=True, random_state=seed
        )
        p_int = probas_oof(build_pipeline(), X_tr, y_tr, interno)
        umbral = mejor_umbral(y_tr, p_int, umbrales)

        modelo = build_pipeline().fit(X_tr, y_tr)
        p_te = modelo.predict_proba(X_te)[:, _indice_positiva(modelo.classes_)]
        precision, recall, f1 = _pfr(y_te, _etiquetar(p_te, umbral))

        umbrales_por_fold.append(umbral)
        f1_por_fold.append(f1)
        precision_por_fold.append(precision)
        recall_por_fold.append(recall)

    return {
        "f1_relevante_anidado": float(np.mean(f1_por_fold)),
        "f1_relevante_anidado_std": float(np.std(f1_por_fold)),
        "precision_relevante_anidado": float(np.mean(precision_por_fold)),
        "recall_relevante_anidado": float(np.mean(recall_por_fold)),
        "umbrales_por_fold": umbrales_por_fold,
        "f1_relevante_anidado_per_fold": f1_por_fold,
    }


def diagnostico_binario(
    build_pipeline: BuildPipeline,
    X: Sequence[str],
    y: Sequence[str],
    cv: int = 5,
    seed: int = 42,
    umbrales: Sequence[float] = UMBRALES_BARRIDO,
) -> dict:
    """Diagnóstico completo: discriminación + barrido ingenuo + calibración honesta."""
    skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=seed)
    p_rel = probas_oof(build_pipeline(), X, y, skf)

    umbral_ingenuo = mejor_umbral(y, p_rel, umbrales)
    filas = barrido_umbral(y, p_rel, umbrales)
    fila_ingenua = next(f for f in filas if f["umbral"] == umbral_ingenuo)

    resultado = {
        "n": len(list(y)),
        "n_relevante": sum(1 for etiqueta in y if etiqueta == CLASE_POSITIVA),
        "barrido": filas,
        "umbral_ingenuo": umbral_ingenuo,
        "f1_relevante_ingenuo": fila_ingenua["f1"],
        **metricas_sin_umbral(y, p_rel),
        **calibracion_anidada(
            build_pipeline, X, y, n_splits_ext=cv, seed=seed, umbrales=umbrales
        ),
    }
    resultado["optimismo"] = (
        resultado["f1_relevante_ingenuo"] - resultado["f1_relevante_anidado"]
    )
    return resultado

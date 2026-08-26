"""Evaluación y calibración del sub-clasificador de capa 2 (multiclase).

Adapta la maquinaria de `calibracion.py` (binaria) al caso de 3 clases con
abstención por confianza. Dos preguntas separadas, igual que en la capa 1:

1. **¿El modelo discrimina con el umbral dado?** — cobertura, precisión por
   clase sobre las no-abstenidas, matriz de confusión 3×3 y F1 macro, con la
   dispersión entre folds.
2. **¿Dónde conviene cortar?** — calibración del umbral en un fold **interno**
   (maximizando cobertura sujeta a un piso de precisión por clase), medida en
   un fold externo intacto.

Ver design de `add-tipo-caso-classifier`, Decisión 3.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from sklearn.base import clone
from sklearn.metrics import confusion_matrix, f1_score, precision_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

CLASES_TIPO_CASO = ("femicidio", "tentativa", "contexto")

UMBRALES_BARRIDO_TIPO_CASO: tuple[float, ...] = tuple(
    round(0.05 * i, 2) for i in range(8, 21)
)

BuildPipeline = Callable[[], Pipeline]


def probas_oof_sub(
    pipeline: Pipeline,
    X: Sequence[str],
    y: Sequence[str],
    cv: StratifiedKFold,
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Probabilidades out-of-fold por clase para cada documento.

    Devuelve `(probs, clases)` donde `clases` es el orden de las columnas.
    Cada probabilidad la produce un modelo que no vio ese documento al entrenar.
    """
    probs = cross_val_predict(pipeline, list(X), list(y), cv=cv, method="predict_proba")
    clases = tuple(str(c) for c in np.unique(list(y)))
    return probs, clases


def _aplicar_abstencion(
    probs: np.ndarray, clases: Sequence[str], umbral: float
) -> tuple[list[str | None], np.ndarray, np.ndarray]:
    """Aplica el umbral de abstención sobre las probabilidades por fila.

    Devuelve (etiquetas, indices_no_abstenidas, scores_max).
    """
    scores = probs.max(axis=1)
    argmax = probs.argmax(axis=1)
    no_abst = scores >= umbral
    etiquetas: list[str | None] = [None] * probs.shape[0]
    indices = np.nonzero(no_abst)[0]
    for i in indices:
        etiquetas[i] = str(clases[argmax[i]])
    return etiquetas, no_abst, scores


def evaluacion_cv_subclasificador(
    pipeline: Pipeline,
    X: Sequence[str],
    y: Sequence[str],
    cv: StratifiedKFold,
    umbral: float,
) -> dict:
    """Métricas de la capa 2 por validación cruzada con el umbral dado.

    Cobertura = fracción de no-abstenidas; precisión por clase y F1 macro se
    computan SOLO sobre las no-abstenidas; la matriz de confusión es 3×3
    acumulada sobre las predicciones out-of-fold.
    """
    probs, clases = probas_oof_sub(pipeline, X, y, cv)
    etiquetas, no_abst, _ = _aplicar_abstencion(probs, clases, umbral)

    y_true = np.asarray(list(y))
    y_abst = np.asarray([etiquetas[i] for i in range(len(etiquetas)) if no_abst[i]])
    y_true_abst = y_true[no_abst]

    n = len(list(y))
    n_abst = int((~no_abst).sum())
    cobertura = float(no_abst.mean())

    if n_abst < len(y):
        # métricas sobre no-abstenidas
        precision = precision_score(
            y_true_abst, y_abst, labels=list(clases), average=None, zero_division=0
        )
        f1m = float(f1_score(y_true_abst, y_abst, labels=list(clases), average="macro"))
        cm = confusion_matrix(
            y_true_abst, y_abst, labels=list(clases)
        )
    else:
        precision = np.zeros(len(clases))
        f1m = 0.0
        cm = np.zeros((len(clases), len(clases)), dtype=int)

    resultado: dict = {
        "n": n,
        "n_abstenciones": n_abst,
        "cobertura": cobertura,
        "matriz_confusion": cm,
        "clases": list(clases),
        "f1_macro": f1m,
        "f1_macro_std": float("nan"),
        "cobertura_std": float("nan"),
    }
    for i, clase in enumerate(clases):
        resultado[f"precision_{clase}"] = float(precision[i])

    # dispersión entre folds del F1 macro y la cobertura
    f1s: list[float] = []
    cobs: list[float] = []
    for train_idx, test_idx in cv.split(list(X), list(y)):
        modelo = pipeline  # ya entrenado sobre todo; aquí se re-entrena por fold
        modelo = _reentrenar(pipeline, X, y, train_idx)
        p_fold = modelo.predict_proba([list(X)[i] for i in test_idx])
        y_fold = np.asarray(list(y))[test_idx]
        labels_fold, no_abst_fold, _ = _aplicar_abstencion(p_fold, clases, umbral)
        y_true_f = y_fold[no_abst_fold]
        y_pred_f = np.asarray(
            [labels_fold[i] for i in range(len(labels_fold)) if no_abst_fold[i]]
        )
        cobs.append(float(no_abst_fold.mean()))
        if len(y_true_f) > 0:
            f1s.append(float(f1_score(
                y_true_f, y_pred_f, labels=list(clases), average="macro",
                zero_division=0,
            )))
        else:
            f1s.append(0.0)

    resultado["f1_macro_std"] = float(np.std(f1s))
    resultado["cobertura_std"] = float(np.std(cobs))
    return resultado


def _reentrenar(
    pipeline: Pipeline, X: Sequence[str], y: Sequence[str], train_idx: np.ndarray
) -> Pipeline:
    modelo = clone(pipeline)
    modelo.fit(
        [list(X)[i] for i in train_idx],
        [list(y)[i] for i in train_idx],
    )
    return modelo


def _mejor_umbral_por_piso_precision(
    y_tr: Sequence[str],
    p_int: np.ndarray,
    clases: Sequence[str],
    umbrales: Sequence[float],
    piso_precision: float,
) -> float:
    """Umbral que maximiza cobertura sujeta a precisión ≥ piso por clase.

    Sobre las probabilidades out-of-fold del fold interno: para cada umbral
    candidato se computa la precisión de cada clase sobre las no-abstenidas;
    se acepta el umbral más bajo (mayor cobertura) que cumple el piso en todas
    las clases. Si ninguno cumple, se elige el que tenga mayor cobertura.
    """
    y_true = np.asarray(list(y_tr))
    mejor_umbral = float("-inf")
    mejor_rank = (-1.0, -1.0)  # (cumple_piso, cobertura)

    for umbral in umbrales:
        etiquetas, no_abst, _ = _aplicar_abstencion(p_int, clases, umbral)
        if not no_abst.any():
            continue
        y_true_a = y_true[no_abst]
        y_pred_a = np.asarray(
            [etiquetas[i] for i in range(len(etiquetas)) if no_abst[i]]
        )
        prec = precision_score(
            y_true_a, y_pred_a, labels=list(clases), average=None, zero_division=0
        )
        cobertura = float(no_abst.mean())
        cumple = bool(float(np.min(prec)) >= piso_precision)
        rank = (float(cumple), cobertura)
        if rank > mejor_rank:
            mejor_rank = rank
            mejor_umbral = float(umbral)

    return mejor_umbral


def calibracion_umbral_piso(
    build_pipeline: BuildPipeline,
    X: Sequence[str],
    y: Sequence[str],
    piso_precision: float = 0.90,
    n_splits_ext: int = 5,
    n_splits_int: int = 5,
    seed: int = 42,
    umbrales: Sequence[float] = UMBRALES_BARRIDO_TIPO_CASO,
) -> dict:
    """Calibra el umbral en fold interno y mide en el externo (honesto).

    En cada fold externo: fold interno elige el umbral que maximiza cobertura
    con precisión ≥ piso por clase (sobre no-abstenidas); ese umbral se aplica
    al fold externo intacto, reportando cobertura y precisiones reales.
    """
    X_arr = np.asarray(list(X), dtype=object)
    y_arr = np.asarray(list(y))
    externo = StratifiedKFold(n_splits=n_splits_ext, shuffle=True, random_state=seed)

    umbrales_por_fold: list[float] = []
    cobertura_por_fold: list[float] = []
    precisiones_por_fold: list[dict[str, float]] = []

    for train_idx, test_idx in externo.split(X_arr, y_arr):
        X_tr, y_tr = list(X_arr[train_idx]), list(y_arr[train_idx])
        X_te, y_te = list(X_arr[test_idx]), list(y_arr[test_idx])

        interno = StratifiedKFold(
            n_splits=n_splits_int, shuffle=True, random_state=seed
        )
        p_int, clases = probas_oof_sub(build_pipeline(), X_tr, y_tr, interno)
        umbral = _mejor_umbral_por_piso_precision(
            y_tr, p_int, clases, umbrales, piso_precision
        )

        modelo = build_pipeline().fit(X_tr, y_tr)
        p_te = modelo.predict_proba(X_te)
        etiquetas, no_abst, _ = _aplicar_abstencion(p_te, clases, umbral)
        y_true_te = np.asarray(list(y_te))
        cobertura = float(no_abst.mean())
        prec: dict[str, float] = {}
        if no_abst.any():
            y_true_a = y_true_te[no_abst]
            y_pred_a = np.asarray(
                [etiquetas[i] for i in range(len(etiquetas)) if no_abst[i]]
            )
            vals = precision_score(
                y_true_a, y_pred_a, labels=list(clases), average=None, zero_division=0
            )
            prec = {clase: float(v) for clase, v in zip(clases, vals)}
        else:
            prec = {clase: 0.0 for clase in clases}

        umbrales_por_fold.append(umbral)
        cobertura_por_fold.append(cobertura)
        precisiones_por_fold.append(prec)

    precisiones_por_clase = {
        clase: float(np.mean([p[clase] for p in precisiones_por_fold]))
        for clase in CLASES_TIPO_CASO
    }

    return {
        "umbrales_por_fold": umbrales_por_fold,
        "cobertura_reportada": float(np.mean(cobertura_por_fold)),
        "cobertura_reportada_std": float(np.std(cobertura_por_fold)),
        "precision_reportada_por_clase": precisiones_por_clase,
        "precisiones_por_fold": precisiones_por_fold,
    }
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

CLASES_TIPO_CASO = ("femicidio", "tentativa", "contexto")


def cargar_doradas(csv_path: str | Path, label_col: str = "tipo_caso") -> list[dict]:
    """Carga las 73 etiquetas doradas: (titulo, contenido, tipo_caso)."""
    filas: list[dict] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            filas.append({
                "id": int(row["id"]),
                "titulo": row["titulo"],
                "contenido": row["contenido"],
                "tipo_caso": row[label_col],
            })
    return filas


def evaluar_clasificacion(
    doradas: list[dict],
    predicciones: list[dict],
    umbral: float = 0.0,
) -> dict:
    """Mide tipo_caso del LLM contra las doradas, con abstención.

    - `predicciones`: lista de dicts con {tipo_caso, confianza} por noticia.
    - Cobertura = fracción no abstenida (confianza >= umbral y tipo_caso no None).
    - Precisión/recall/F1 por clase y F1 macro SOLO sobre no-abstenidas.
    """
    assert len(doradas) == len(predicciones), "doradas y predicciones deben alinearse"

    y_true: list[str] = []
    y_pred: list[str] = []
    n_abst = 0
    n_no_aplica = 0
    for dorada, pred in zip(doradas, predicciones):
        tipo = pred.get("tipo_caso")
        confianza = pred.get("confianza", 0.0)
        if tipo is None or confianza < umbral:
            n_abst += 1
            continue
        # `no_aplica` no es abstención: sobre las doradas (todas casos reales)
        # es un error de clasificación y tiene que pesar en el recall.
        if tipo == "no_aplica":
            n_no_aplica += 1
        y_true.append(dorada["tipo_caso"])
        y_pred.append(tipo)

    n = len(doradas)
    cobertura = float(len(y_pred)) / n if n else 0.0
    if not y_pred:
        return {
            "n": n,
            "n_abstenciones": n,
            "n_no_aplica": 0,
            "cobertura": 0.0,
            "f1_macro": 0.0,
            "precision_por_clase": {c: 0.0 for c in CLASES_TIPO_CASO},
            "recall_por_clase": {c: 0.0 for c in CLASES_TIPO_CASO},
            "matriz_confusion": np.zeros(
                (3, 3), dtype=int
            ).tolist(),
            "clases": list(CLASES_TIPO_CASO),
        }

    labels = list(CLASES_TIPO_CASO)
    prec = precision_score(y_true, y_pred, labels=labels, average=None, zero_division=0)
    rec = recall_score(y_true, y_pred, labels=labels, average=None, zero_division=0)

    return {
        "n": n,
        "n_abstenciones": n_abst,
        "n_no_aplica": n_no_aplica,
        "cobertura": cobertura,
        "precision_por_clase": dict(zip(labels, [float(p) for p in prec])),
        "recall_por_clase": dict(zip(labels, [float(r) for r in rec])),
        "f1_macro": float(f1_score(
            y_true, y_pred, labels=labels, average="macro", zero_division=0
        )),
        "matriz_confusion": confusion_matrix(
            y_true, y_pred, labels=labels
        ).tolist(),
        "clases": labels,
    }


def evaluar_ufem(
    muestra: list[dict],
) -> list[dict]:
    """Evalúa campos UFEM sobre una muestra leída manualmente.

    Cada ítem de `muestra`:
      {"victima_esperada": str|None, "victima_predicha": str|None,
       "agresor_esperado": str|None, "agresor_predicho": str|None,
       "nota": "..."}

    Devuelve lista de dicts (matches y diffs) más precisa de recall por caso real.
    """
    filas = []
    for m in muestra:
        ve = m.get("victima_esperada")
        vp = m.get("victima_predicha")
        ae = m.get("agresor_esperado")
        ap = m.get("agresor_predicho")
        filas.append({
            "victima_match": _match(ve, vp),
            "agresor_match": _match(ae, ap),
            "victima_esperada": ve,
            "victima_predicha": vp,
            "agresor_esperado": ae,
            "agresor_predicho": ap,
            "nota": m.get("nota", ""),
        })
    return filas


def _match(esperado: str | None, predicho: str | None) -> bool:
    if esperado is None and predicho is None:
        return True  # ambos sin dato: se considera match (no inventado)
    if esperado is None or predicho is None:
        return False
    a = esperado.lower().strip()
    b = predicho.lower().strip()
    return a in b or b in a or a == b
#!/usr/bin/env python
"""Reporte de calibración del clasificador binario.

Artefacto reproducible del umbral de decisión: regenera la tabla de F3b §10.2 y
agrega lo que faltaba — métricas independientes del umbral y la estimación
honesta por validación cruzada anidada.

Uso:
    uv run python scripts/calibrar_umbral.py \
        --csv dataset_labels_binario.csv \
        --label-col "Clasificador Binario" \
        --output docs/calibracion-umbral.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from femiscraper.classifier.calibracion import (  # noqa: E402
    UMBRALES_BARRIDO,
    diagnostico_binario,
    es_binario,
)
from femiscraper.classifier.predictor import UMBRAL_RELEVANTE_DEFAULT  # noqa: E402
from femiscraper.classifier.trainer import ClassifierTrainer  # noqa: E402

CRITERIO_TF = 0.80


def _tabla_barrido(diag: dict) -> list[str]:
    lineas = [
        "| Umbral | P(relevante) | R(relevante) | F1(relevante) | |",
        "|---:|---:|---:|---:|:--|",
    ]
    for fila in diag["barrido"]:
        marcas = []
        if fila["umbral"] == diag["umbral_ingenuo"]:
            marcas.append("máx.")
        if fila["umbral"] == UMBRAL_RELEVANTE_DEFAULT:
            marcas.append("**default actual**")
        lineas.append(
            f"| {fila['umbral']:.2f} | {fila['precision']:.3f} | "
            f"{fila['recall']:.3f} | {fila['f1']:.3f} | {' · '.join(marcas)} |"
        )
    return lineas


def _reporte(diag: dict, csv_path: Path, label_col: str, cv: int) -> str:
    prevalencia = diag["auc_pr_baseline"]
    lift = diag["auc_pr"] / prevalencia if prevalencia else float("nan")
    umbrales = diag["umbrales_por_fold"]
    estable = len(set(umbrales)) == 1

    lineas = [
        "# Calibración del umbral — clasificador binario",
        "",
        f"Dataset: `{csv_path.name}` · columna `{label_col}` · "
        f"{diag['n']} documentos ({diag['n_relevante']} `relevante`, "
        f"prevalencia {prevalencia:.3f})",
        f"CV: StratifiedKFold({cv}, shuffle, seed=42) · "
        f"barrido {UMBRALES_BARRIDO[0]:.2f}–{UMBRALES_BARRIDO[-1]:.2f} paso 0.05",
        "",
        "## 1. Discriminación (independiente del umbral)",
        "",
        "| Métrica | Valor |",
        "|---|---:|",
        f"| AUC-PR (average precision) | **{diag['auc_pr']:.3f}** |",
        f"| AUC-PR de referencia (azar = prevalencia) | {prevalencia:.3f} |",
        f"| Lift sobre el azar | {lift:.2f}× |",
        f"| ROC-AUC | {diag['roc_auc']:.3f} |",
        "",
        "> Estas métricas no dependen de dónde se corte: miden si el ranking de "
        "`P(relevante)` separa las clases. Responden \"¿el modelo discrimina?\" "
        "por separado de \"¿dónde conviene cortar?\".",
        "",
        "## 2. Barrido de umbral (procedimiento de F3b §10.2)",
        "",
        *_tabla_barrido(diag),
        "",
        f"Máximo del barrido: **F1(relevante) = {diag['f1_relevante_ingenuo']:.3f} "
        f"con umbral {diag['umbral_ingenuo']:.2f}**.",
        "",
        "> [!warning] Este número es optimista",
        "> El umbral se elige maximizando la misma métrica que después se reporta, "
        "sobre las mismas predicciones. No es una estimación de generalización.",
        "",
        "## 3. Estimación honesta — CV anidada",
        "",
        "El umbral se calibra en un fold **interno** (solo con datos de "
        "entrenamiento) y se evalúa sobre el fold externo intacto.",
        "",
        "| Métrica | Valor |",
        "|---|---:|",
        f"| **F1(relevante) anidado** | **{diag['f1_relevante_anidado']:.3f}** "
        f"± {diag['f1_relevante_anidado_std']:.3f} |",
        f"| Precisión(relevante) | {diag['precision_relevante_anidado']:.3f} |",
        f"| Recall(relevante) | {diag['recall_relevante_anidado']:.3f} |",
        f"| Optimismo del barrido ingenuo | {diag['optimismo']:+.3f} |",
        "",
        "Umbral elegido por cada fold externo: "
        + ", ".join(f"{u:.2f}" for u in umbrales)
        + (
            "  → **estable**"
            if estable
            else "  → **inestable**: el corte no es una constante del problema"
        ),
        "",
        "F1 por fold externo: "
        + ", ".join(f"{f:.3f}" for f in diag["f1_relevante_anidado_per_fold"]),
        "",
        "## 4. Veredicto contra el criterio del TF",
        "",
        f"Criterio (F3b §9.4): **F1(`relevante`) ≥ {CRITERIO_TF:.2f}**",
        "",
        f"- Barrido ingenuo: {diag['f1_relevante_ingenuo']:.3f} "
        f"{'✅' if diag['f1_relevante_ingenuo'] >= CRITERIO_TF else '❌'}",
        f"- CV anidada (honesto): {diag['f1_relevante_anidado']:.3f} "
        f"{'✅' if diag['f1_relevante_anidado'] >= CRITERIO_TF else '❌'}",
        "",
    ]
    return "\n".join(lineas)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="dataset_labels_binario.csv")
    parser.add_argument("--label-col", default="Clasificador Binario")
    parser.add_argument("--cv", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default=None, help="Ruta del reporte markdown")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"ERROR: dataset no encontrado: {csv_path}", file=sys.stderr)
        return 1

    trainer = ClassifierTrainer(csv_path, label_col=args.label_col)
    X, y = trainer.load_dataset()

    if not es_binario(y):
        print(
            f"ERROR: se esperaban las clases relevante/irrelevante, "
            f"se encontraron: {sorted(set(y))}",
            file=sys.stderr,
        )
        return 1

    diag = diagnostico_binario(
        trainer.build_pipeline, X, y, cv=args.cv, seed=args.seed
    )
    reporte = _reporte(diag, csv_path, args.label_col, args.cv)
    print(reporte)

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(reporte, encoding="utf-8")
        print(f"\nReporte escrito en: {output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Evalúa la capa 2 (LLM) contra las etiquetas doradas.

Corre el extractor real sobre `dataset_tipo_caso.csv` y reporta cobertura,
precisión/recall por clase, F1 macro y matriz de confusión. Reproduce el número
citado en `docs/capa2-llm.md`.

Uso:
    uv run python scripts/evaluar_capa2.py [--limit N] [--csv RUTA] [--json SALIDA]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from femiscraper.config import settings  # noqa: E402
from femiscraper.llm.evaluacion import (  # noqa: E402
    cargar_doradas,
    evaluar_clasificacion,
)
from femiscraper.llm.extractor import ExtractorError, ExtractorLLM  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="dataset_tipo_caso.csv")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--json", default=None, help="Guardar el reporte en JSON")
    parser.add_argument(
        "--umbral",
        type=float,
        default=None,
        help=f"Umbral de confianza (default: settings = {settings.LLM_UMBRAL_CONFIANZA})",
    )
    args = parser.parse_args()

    doradas = cargar_doradas(args.csv)
    if args.limit:
        doradas = doradas[: args.limit]
    print(f"Doradas cargadas: {len(doradas)}", flush=True)

    extractor = ExtractorLLM(umbral_confianza=args.umbral)
    predicciones = []
    for i, d in enumerate(doradas, 1):
        try:
            r = extractor.extraer(d["titulo"], d["contenido"])
            predicciones.append(
                {"tipo_caso": r.tipo_caso, "confianza": r.confianza}
            )
        except ExtractorError as exc:
            print(f"  [{i}] error: {exc}", file=sys.stderr, flush=True)
            predicciones.append({"tipo_caso": None, "confianza": 0.0})
        if i % 10 == 0:
            print(f"  {i}/{len(doradas)}", flush=True)

    umbral = args.umbral if args.umbral is not None else settings.LLM_UMBRAL_CONFIANZA
    r = evaluar_clasificacion(doradas, predicciones, umbral=umbral)

    print(f"\n=== Capa 2 LLM — {settings.LLM_MODEL} (umbral {umbral}) ===")
    print(f"n                 : {r['n']}")
    print(f"cobertura         : {r['cobertura']:.3f}")
    print(f"abstenciones      : {r['n_abstenciones']}")
    print(f"no_aplica (error) : {r['n_no_aplica']}")
    print(f"F1 macro          : {r['f1_macro']:.3f}")
    print("\nprecisión / recall por clase:")
    for clase in r["clases"]:
        print(
            f"  {clase:<12} P={r['precision_por_clase'][clase]:.3f}"
            f"  R={r['recall_por_clase'][clase]:.3f}"
        )
    print(f"\nmatriz de confusión (filas=real, cols=pred) {r['clases']}:")
    for clase, fila in zip(r["clases"], r["matriz_confusion"]):
        print(f"  {clase:<12} {fila}")

    if args.json:
        payload = {
            "modelo": settings.LLM_MODEL,
            "umbral": umbral,
            "metricas": r,
            "predicciones": predicciones,
        }
        Path(args.json).write_text(json.dumps(payload, indent=2, ensure_ascii=False))
        print(f"\nReporte guardado en {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

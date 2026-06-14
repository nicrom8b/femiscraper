from __future__ import annotations

from pathlib import Path

import joblib


class Predictor:
    def __init__(self, model_path: str | Path) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo no encontrado: {model_path}. "
                "Ejecutá `uv run python -m femiscraper train` para generarlo."
            )
        self._pipeline = joblib.load(model_path)

    def predict(self, textos: list[str]) -> list[tuple[str, float]]:
        if not textos:
            return []
        probs = self._pipeline.predict_proba(textos)
        classes = self._pipeline.classes_
        results: list[tuple[str, float]] = []
        for prob_row in probs:
            idx = int(prob_row.argmax())
            results.append((str(classes[idx]), float(prob_row[idx])))
        return results

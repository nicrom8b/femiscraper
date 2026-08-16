from __future__ import annotations

from pathlib import Path

import joblib

# Umbral de decisión para la clase `relevante` en el esquema binario.
# Calibrado por CV (2026-08-12): F1(relevante)=0.803 con 0.45 vs 0.708 con 0.50.
UMBRAL_RELEVANTE_DEFAULT = 0.45


class Predictor:
    def __init__(
        self,
        model_path: str | Path,
        umbral_relevante: float | None = UMBRAL_RELEVANTE_DEFAULT,
    ) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo no encontrado: {model_path}. "
                "Ejecutá `uv run python -m femiscraper train` para generarlo."
            )
        self._pipeline = joblib.load(model_path)
        self._umbral_relevante = umbral_relevante

    def predict(self, textos: list[str]) -> list[tuple[str, float]]:
        if not textos:
            return []
        probs = self._pipeline.predict_proba(textos)
        classes = [str(c) for c in self._pipeline.classes_]

        # El umbral sobre la clase positiva solo aplica al esquema binario
        # relevante/irrelevante; en el ternario se usa argmax como antes.
        usa_umbral = (
            self._umbral_relevante is not None
            and len(classes) == 2
            and "relevante" in classes
        )
        idx_relevante = classes.index("relevante") if usa_umbral else None

        results: list[tuple[str, float]] = []
        for prob_row in probs:
            if idx_relevante is not None:
                p_rel = float(prob_row[idx_relevante])
                if p_rel >= self._umbral_relevante:
                    results.append(("relevante", p_rel))
                else:
                    results.append(("irrelevante", 1.0 - p_rel))
            else:
                idx = int(prob_row.argmax())
                results.append((classes[idx], float(prob_row[idx])))
        return results

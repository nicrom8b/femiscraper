from __future__ import annotations

import csv
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

CLASES_TIPO_CASO = ("femicidio", "tentativa", "contexto")

# Umbral de abstención de la capa 2: se fija en la calibración (tarea 6.4).
# Mientras no esté calibrado, un valor alto fuerza la revisión manual de todo.
UMBRAL_TIPO_CASO = 0.90


class SubclassifierTrainer:
    """Entrenador del sub-clasificador de `tipo_caso` (capa 2 del esquema).

    Reutiliza el pipeline de la capa 1 (TF-IDF 1-2 gramas + LogisticRegression
    con `class_weight='balanced'`). Opera exclusivamente sobre las tres clases
    `femicidio` / `tentativa` / `contexto`, rechazando datasets incompletos o
    con clases desconocidas (spec tipo-caso, art. 5).
    """

    def __init__(self, csv_path: str | Path, label_col: str = "tipo_caso") -> None:
        self.csv_path = Path(csv_path)
        self.label_col = label_col

    def load_dataset(self) -> tuple[list[str], list[str]]:
        X: list[str] = []
        y: list[str] = []
        with open(self.csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                texto = f"{row['titulo']} {row['contenido']}"
                X.append(texto)
                y.append(row[self.label_col])

        clases = set(y)
        desconocidas = clases - set(CLASES_TIPO_CASO)
        if desconocidas:
            raise ValueError(
                "dataset de capa 2 contiene clases fuera del enum "
                f"{CLASES_TIPO_CASO}: {sorted(desconocidas)}"
            )
        ausentes = set(CLASES_TIPO_CASO) - clases
        if ausentes:
            raise ValueError(
                "dataset de capa 2 debe contener las tres clases; "
                f"faltan: {sorted(ausentes)}"
            )
        return X, y

    def build_pipeline(self) -> Pipeline:
        return Pipeline([
            ("tfidf", TfidfVectorizer(
                ngram_range=(1, 2),
                max_features=50_000,
                sublinear_tf=True,
            )),
            ("clf", LogisticRegression(
                class_weight="balanced",
                max_iter=1000,
                C=1.0,
            )),
        ])

    def train(self, output_path: str | Path) -> Pipeline:
        X, y = self.load_dataset()
        pipeline = self.build_pipeline()
        pipeline.fit(X, y)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, output_path)
        return pipeline


class Subclassifier:
    """Predice `tipo_caso` con abstención por confianza (capa 2).

    Si la probabilidad máxima no alcanza `umbral`, devuelve `None` en lugar
    de forzar una etiqueta. El score (probabilidad máxima) se registra igual
    para ordenar la cola de revisión manual (spec tipo-caso, art. 2).
    """

    def __init__(self, model_path: str | Path, umbral: float = UMBRAL_TIPO_CASO) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo de capa 2 no encontrado: {model_path}. "
                "Ejecutá `uv run python -m femiscraper train --esquema tipo-caso` "
                "para generarlo."
            )
        self._pipeline = joblib.load(model_path)
        self._umbral = umbral

    def predict(self, textos: list[str]) -> list[tuple[str | None, float]]:
        if not textos:
            return []
        probs = self._pipeline.predict_proba(textos)
        classes = [str(c) for c in self._pipeline.classes_]
        results: list[tuple[str | None, float]] = []
        for prob_row in probs:
            idx = int(prob_row.argmax())
            score = float(prob_row[idx])
            if score >= self._umbral:
                results.append((classes[idx], score))
            else:
                results.append((None, score))
        return results
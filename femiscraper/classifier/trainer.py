from __future__ import annotations

import csv
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, make_scorer
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.pipeline import Pipeline


class ClassifierTrainer:
    def __init__(self, csv_path: str | Path, label_col: str = "etiqueta") -> None:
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

    def evaluate(
        self, pipeline: Pipeline, X: list[str], y: list[str], cv: int = 5
    ) -> dict:
        skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=42)
        scoring: dict[str, object] = {
            "f1_macro": "f1_macro",
            "precision_macro": "precision_macro",
            "recall_macro": "recall_macro",
        }
        # En esquema binario, el criterio del TF es F1 de la clase `relevante`
        if "relevante" in set(y):
            scoring["f1_relevante"] = make_scorer(f1_score, pos_label="relevante")
        results = cross_validate(
            pipeline, X, y, cv=skf, scoring=scoring, return_train_score=False
        )
        metrics: dict = {}
        for metric in scoring:
            key = f"test_{metric}"
            metrics[metric] = float(results[key].mean())
            metrics[f"{metric}_per_fold"] = results[key].tolist()
        return metrics

    def train(self, output_path: str | Path) -> dict:
        X, y = self.load_dataset()
        pipeline = self.build_pipeline()
        metrics = self.evaluate(pipeline, X, y)
        pipeline.fit(X, y)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, output_path)
        return metrics

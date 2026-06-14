from __future__ import annotations

import csv
from pathlib import Path

import pytest


REAL_CSV = Path(__file__).resolve().parents[2] / "dataset_labels.csv"


def _make_synthetic_csv(tmp_path: Path, n: int = 50) -> Path:
    csv_path = tmp_path / "dataset.csv"
    labels = ["irrelevante"] * 30 + ["femicidio"] * 10 + ["tentativa"] * 10
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["titulo", "contenido", "clasificacion"])
        writer.writeheader()
        for i in range(n):
            writer.writerow({
                "titulo": f"Noticia {i} sobre el caso",
                "contenido": f"Contenido de la noticia {i} con detalles del hecho policial en Jujuy",
                "clasificacion": labels[i % len(labels)],
            })
    return csv_path


@pytest.fixture
def synthetic_csv(tmp_path: Path) -> Path:
    return _make_synthetic_csv(tmp_path)

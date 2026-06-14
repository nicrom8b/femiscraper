from __future__ import annotations

import csv
from pathlib import Path
from unittest.mock import patch

import pytest


def _make_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "dataset.csv"
    labels = ["irrelevante"] * 30 + ["femicidio"] * 10 + ["tentativa"] * 10
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["titulo", "contenido", "clasificacion"])
        writer.writeheader()
        for i in range(50):
            writer.writerow({
                "titulo": f"Noticia {i}",
                "contenido": f"Contenido {i} sobre femicidio en Jujuy",
                "clasificacion": labels[i % len(labels)],
            })
    return csv_path


class TestCmdTrain:
    def test_guarda_modelo_y_imprime_metricas(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from femiscraper.main import cmd_train
        import argparse

        csv_path = _make_csv(tmp_path)
        output = tmp_path / "models" / "clf.joblib"
        args = argparse.Namespace(csv=str(csv_path), output=str(output), cv=3)
        cmd_train(args)

        assert output.exists()
        captured = capsys.readouterr()
        assert "F1 macro" in captured.out

    def test_train_csv_no_existe_sale_no_cero(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from femiscraper.main import cmd_train
        import argparse

        args = argparse.Namespace(
            csv=str(tmp_path / "no_existe.csv"),
            output=str(tmp_path / "clf.joblib"),
            cv=3,
        )
        with pytest.raises(SystemExit, match="1"):
            cmd_train(args)

    def test_train_warning_si_f1_bajo(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from femiscraper.main import cmd_train
        import argparse
        from femiscraper.classifier.trainer import ClassifierTrainer

        csv_path = _make_csv(tmp_path)
        output = tmp_path / "models" / "clf.joblib"

        with patch.object(ClassifierTrainer, "evaluate", return_value={
            "f1_macro": 0.5,
            "precision_macro": 0.5,
            "recall_macro": 0.5,
            "f1_macro_per_fold": [0.5],
            "precision_macro_per_fold": [0.5],
            "recall_macro_per_fold": [0.5],
        }):
            args = argparse.Namespace(csv=str(csv_path), output=str(output), cv=3)
            cmd_train(args)

        captured = capsys.readouterr()
        assert "[WARN]" in captured.out
        assert "0.500" in captured.out

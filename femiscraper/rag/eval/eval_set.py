from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class QueryAnnotation:
    id: str
    tipo: str
    query: str
    relevant_ids: frozenset[int]
    notas: str | None = None


def load_eval_set(path: Path) -> list[QueryAnnotation]:
    if not path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    seen_ids: set[str] = set()
    annotations: list[QueryAnnotation] = []

    for entry in raw:
        qid = entry["id"]
        if qid in seen_ids:
            raise ValueError(f"id duplicado en el eval set: '{qid}'")
        seen_ids.add(qid)

        relevant_ids = entry["relevant_ids"]
        if relevant_ids is None:
            raise ValueError(f"relevant_ids es None para query '{qid}'")

        annotations.append(
            QueryAnnotation(
                id=qid,
                tipo=entry["tipo"],
                query=entry["query"],
                relevant_ids=frozenset(int(x) for x in relevant_ids),
                notas=entry.get("notas"),
            )
        )

    return annotations

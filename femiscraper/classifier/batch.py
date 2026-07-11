from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from femiscraper.classifier.predictor import Predictor
from femiscraper.storage.repository import NoticiaRepository


def classify_pending(session: Session, model_path: str | Path, batch_size: int) -> dict[str, int]:
    predictor = Predictor(model_path)
    repo = NoticiaRepository(session)

    total_por_clase: dict[str, int] = {}
    batch: list = []

    for noticia in repo.sin_clasificar():
        batch.append(noticia)
        if len(batch) >= batch_size:
            _flush_batch(predictor, repo, batch, total_por_clase)
            batch = []

    if batch:
        _flush_batch(predictor, repo, batch, total_por_clase)

    session.commit()
    return total_por_clase


def _flush_batch(predictor: Predictor, repo: NoticiaRepository, batch: list, total_por_clase: dict[str, int]) -> None:
    textos = [f"{n.titulo} {n.contenido}" for n in batch]
    results = predictor.predict(textos)
    for noticia, (clase, score) in zip(batch, results):
        repo.actualizar_clasificacion(noticia.id, clase, score)
        total_por_clase[clase] = total_por_clase.get(clase, 0) + 1

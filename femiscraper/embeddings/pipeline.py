import logging
import time
from dataclasses import dataclass

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder
from femiscraper.storage.repository import NoticiaRepository

logger = logging.getLogger(__name__)


@dataclass
class PipelineStats:
    procesadas: int = 0
    fallidas: int = 0
    skipped: int = 0
    duracion_seg: float = 0.0
    modelo: str = ""


class EmbeddingPipeline:
    def __init__(self, embedder: Embedder, repo: NoticiaRepository, batch_size: int = 32) -> None:
        self._embedder = embedder
        self._repo = repo
        self._batch_size = batch_size

    def run(self, include_unclassified: bool = False) -> PipelineStats:
        if self._embedder.dim != settings.EMBEDDING_DIM:
            raise ValueError(
                f"El embedder '{self._embedder.name}' produce vectores de dim={self._embedder.dim}, "
                f"pero la BD espera dim={settings.EMBEDDING_DIM}. "
                f"Generá una nueva migración Alembic para alterar la columna embedding."
            )

        stats = PipelineStats(modelo=self._embedder.name)
        t0 = time.monotonic()
        batch: list = []

        def _flush(current_batch: list) -> bool:
            batch_ids = [n.id for n in current_batch]
            textos = [n.contenido for n in current_batch]
            try:
                vectores = self._embedder.embed_documents(textos)
            except Exception as exc:
                logger.error("Falla al embebir batch: %s", exc)
                stats.fallidas += len(current_batch)
                return False
            for noticia_id, vector in zip(batch_ids, vectores):
                try:
                    with self._repo._session.begin_nested():
                        self._repo.guardar_embedding(noticia_id, vector, self._embedder.name)
                    stats.procesadas += 1
                except Exception as exc:
                    logger.error("Falla al persistir embedding para id=%s: %s", noticia_id, exc)
                    stats.fallidas += 1
            return True

        for noticia in self._repo.pendientes_de_embedding(include_unclassified=include_unclassified):
            batch.append(noticia)
            if len(batch) >= self._batch_size:
                if not _flush(batch):
                    break
                batch = []

        if batch:
            _flush(batch)

        stats.duracion_seg = time.monotonic() - t0
        return stats

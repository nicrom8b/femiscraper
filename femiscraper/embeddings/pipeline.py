import logging
import time
from dataclasses import dataclass

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder
from femiscraper.embeddings.fragmentos import (
    fragmentar,
    texto_de_fragmento,
    texto_para_indexar,
)
from femiscraper.storage.repository import NoticiaRepository

logger = logging.getLogger(__name__)


@dataclass
class PipelineStats:
    procesadas: int = 0
    fallidas: int = 0
    skipped: int = 0
    fragmentos: int = 0
    duracion_seg: float = 0.0
    modelo: str = ""


class EmbeddingPipeline:
    """Indexa cada nota completa: la limpia, la parte en fragmentos con el
    título antepuesto y guarda un vector por fragmento."""

    def __init__(self, embedder: Embedder, repo: NoticiaRepository, batch_size: int = 32) -> None:
        self._embedder = embedder
        self._repo = repo
        self._batch_size = batch_size

    def run(self, include_unclassified: bool = False, reindexar: bool = False) -> PipelineStats:
        if self._embedder.dim != settings.EMBEDDING_DIM:
            raise ValueError(
                f"El embedder '{self._embedder.name}' produce vectores de dim={self._embedder.dim}, "
                f"pero la BD espera dim={settings.EMBEDDING_DIM}. "
                f"Generá una nueva migración Alembic para alterar la columna embedding."
            )

        stats = PipelineStats(modelo=self._embedder.name)
        t0 = time.monotonic()
        tokenizador = self._embedder.tokenizador
        batch: list = []

        def _flush(current_batch: list) -> bool:
            # (id, [fragmentos]) por nota; los textos de todo el lote van en
            # una sola llamada al embedder.
            por_nota: list[tuple[int, list[str]]] = []
            textos: list[str] = []
            for n in current_batch:
                fragmentos = fragmentar(texto_para_indexar(n), tokenizador)
                if not fragmentos:
                    logger.warning("Noticia id=%s sin texto indexable, se omite", n.id)
                    stats.skipped += 1
                    continue
                por_nota.append((n.id, fragmentos))
                textos.extend(texto_de_fragmento(n.titulo, f, tokenizador) for f in fragmentos)
            if not por_nota:
                return True
            try:
                vectores = self._embedder.embed_documents(textos)
            except Exception as exc:
                logger.error("Falla al embebir batch: %s", exc)
                stats.fallidas += len(por_nota)
                return False
            pos = 0
            for noticia_id, fragmentos in por_nota:
                propios = vectores[pos : pos + len(fragmentos)]
                pos += len(fragmentos)
                try:
                    # Transacción anidada: o quedan todos los fragmentos de la
                    # nota o ninguno.
                    with self._repo._session.begin_nested():
                        self._repo.guardar_fragmentos(
                            noticia_id, list(zip(fragmentos, propios)), self._embedder.name
                        )
                    stats.procesadas += 1
                    stats.fragmentos += len(fragmentos)
                except Exception as exc:
                    logger.error("Falla al persistir fragmentos para id=%s: %s", noticia_id, exc)
                    stats.fallidas += 1
            return True

        pendientes = self._repo.pendientes_de_embedding(
            include_unclassified=include_unclassified, reindexar=reindexar
        )
        # Con `reindexar` cada nota guardada sigue cumpliendo el filtro: hay que
        # materializar la lista para no recorrerla mientras cambia.
        if reindexar:
            pendientes = list(pendientes)
        for noticia in pendientes:
            batch.append(noticia)
            if len(batch) >= self._batch_size:
                if not _flush(batch):
                    break
                batch = []
        else:
            if batch:
                _flush(batch)

        stats.duracion_seg = time.monotonic() - t0
        return stats

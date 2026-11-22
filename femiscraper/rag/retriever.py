from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from femiscraper.rag.filters import RAGFilters
from femiscraper.storage.models import Noticia

MAX_TOP_K = 100

logger = logging.getLogger(__name__)


def validar_top_k(top_k: int) -> None:
    if not (1 <= top_k <= MAX_TOP_K):
        raise ValueError(f"top_k debe estar en [1, {MAX_TOP_K}], recibido: {top_k}")


@dataclass
class RetrievedDoc:
    noticia: Noticia
    distancia: float
    rank: int


@dataclass
class RetrievalResult:
    docs: list[RetrievedDoc]
    query: str
    embedder_model: str
    filtros: RAGFilters | None
    duracion_ms: int


class Retriever:
    def __init__(self, embedder, repo, top_k: int = 5) -> None:
        validar_top_k(top_k)
        self._embedder = embedder
        self._repo = repo
        self._top_k = top_k

    def con_repo(self, repo) -> Retriever:
        """Mismo embedder y `top_k`, otro repositorio.

        El MCP comparte un Retriever entre requests (cargar el embedder es caro)
        pero cada request usa su propia sesión: una sesión compartida queda
        `idle in transaction` entre requests y no es segura entre hilos.
        """
        return Retriever(self._embedder, repo, top_k=self._top_k)

    def retrieve(
        self,
        query: str,
        filtros: RAGFilters | None = None,
        top_k: int | None = None,
    ) -> RetrievalResult:
        """`top_k` por llamada: el Retriever es un singleton compartido entre requests."""
        if not query or not query.strip():
            raise ValueError("query no puede estar vacio")
        if top_k is None:
            top_k = self._top_k
        validar_top_k(top_k)

        t0 = time.monotonic()
        vec = self._embedder.embed_query(query)
        repo_filtros = filtros.to_repo_dict() if filtros is not None else None
        if repo_filtros == {}:
            repo_filtros = None
        rows = self._repo.buscar_por_similitud(
            vec, top_k=top_k, filtros=repo_filtros
        )
        duracion_ms = int((time.monotonic() - t0) * 1000)

        docs = [
            RetrievedDoc(noticia=n, distancia=dist, rank=i + 1)
            for i, (n, dist) in enumerate(rows)
        ]

        result = RetrievalResult(
            docs=docs,
            query=query,
            embedder_model=self._embedder.name,
            filtros=filtros,
            duracion_ms=duracion_ms,
        )

        logger.info(
            "retrieve query=%r top_k=%d filtros=%r duracion_ms=%d n_docs=%d",
            query,
            top_k,
            repo_filtros,
            duracion_ms,
            len(docs),
        )
        if logger.isEnabledFor(logging.DEBUG):
            ids_dists = [(d.noticia.id, d.distancia) for d in docs]
            logger.debug("retrieve ids_distancias=%r", ids_dists)

        return result

from femiscraper.embeddings.embedder import Embedder, _make_name_safe

try:
    from sentence_transformers import SentenceTransformer
except ImportError:  # pragma: no cover - extra 'ml' no instalado
    SentenceTransformer = None  # type: ignore[assignment,misc]


class LocalEmbedder(Embedder):
    def __init__(
        self,
        model_id: str,
        dim: int,
        passage_prefix: str = "",
        query_prefix: str = "",
        device: str | None = None,
    ) -> None:
        if SentenceTransformer is None:
            raise ImportError(
                "sentence-transformers no está instalado. "
                "Ejecutá: uv sync --extra ml"
            )
        self.name = model_id
        self.name_safe = _make_name_safe(model_id)
        self.dim = dim
        self._passage_prefix = passage_prefix
        self._query_prefix = query_prefix
        self._model = SentenceTransformer(model_id, device=device or "auto")

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        if self._passage_prefix:
            texts = [self._passage_prefix + t for t in texts]
        return self._model.encode(texts, convert_to_numpy=True).tolist()

    def _encode_query(self, query: str) -> list[float]:
        if self._query_prefix:
            query = self._query_prefix + query
        return self._model.encode([query], convert_to_numpy=True)[0].tolist()

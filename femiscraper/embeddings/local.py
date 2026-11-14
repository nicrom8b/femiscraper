from femiscraper.embeddings.embedder import Embedder, _make_name_safe

try:
    from sentence_transformers import SentenceTransformer
except ImportError:  # pragma: no cover - extra 'ml' no instalado
    SentenceTransformer = None  # type: ignore[assignment,misc]


class _TokenizadorModelo:
    """Tokenizador del propio modelo, sin tokens especiales ni truncado."""

    def __init__(self, tokenizer) -> None:
        self._tokenizer = tokenizer

    def codificar(self, texto: str) -> list:
        return self._tokenizer.encode(texto, add_special_tokens=False, verbose=False)

    def decodificar(self, tokens: list) -> str:
        return self._tokenizer.decode(tokens, skip_special_tokens=True)


class LocalEmbedder(Embedder):
    def __init__(
        self,
        model_id: str,
        dim: int,
        passage_prefix: str = "",
        query_prefix: str = "",
        device: str | None = None,
        threads: int | None = None,
        ruta: str | None = None,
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
        if threads:
            # Tope de hilos de CPU: el servidor de producción se reinició bajo
            # una carga sostenida de 6 núcleos (2026-11-14).
            import torch

            torch.set_num_threads(threads)
        # `ruta`: pesos en disco; `name` sigue siendo el id del modelo, que es
        # lo que se registra en la base.
        self._model = SentenceTransformer(ruta or model_id, device=device or "auto")
        self._tokenizador = _TokenizadorModelo(self._model.tokenizer)

    @property
    def tokenizador(self) -> _TokenizadorModelo:
        return self._tokenizador

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        if self._passage_prefix:
            texts = [self._passage_prefix + t for t in texts]
        return self._model.encode(texts, convert_to_numpy=True).tolist()

    def _encode_query(self, query: str) -> list[float]:
        if self._query_prefix:
            query = self._query_prefix + query
        return self._model.encode([query], convert_to_numpy=True)[0].tolist()

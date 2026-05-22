import time

from pydantic import SecretStr

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder, _make_name_safe

_VOYAGE_DIMS: dict[str, int] = {
    "voyage-3": 1024,
    "voyage-3-lite": 512,
    "voyage-3-large": 1024,
}

_RETRY_DELAYS = [1, 4, 16]


class VoyageEmbedder(Embedder):
    def __init__(
        self,
        model: str = "voyage-3",
        api_key: SecretStr | None = None,
    ) -> None:
        import voyageai

        resolved_key = api_key or settings.VOYAGE_API_KEY
        if resolved_key is None:
            raise ValueError(
                "VoyageEmbedder requiere VOYAGE_API_KEY. "
                "Pasala como api_key= o configurá VOYAGE_API_KEY en .env"
            )

        self.name = model
        self.name_safe = _make_name_safe(model)
        self.dim = _VOYAGE_DIMS.get(model, 1024)
        self._model = model
        self._client = voyageai.Client(api_key=resolved_key.get_secret_value())

    def _with_retry(self, callable):
        import voyageai

        last_exc = None
        for delay in _RETRY_DELAYS:
            try:
                return callable()
            except voyageai.error.RateLimitError as exc:
                last_exc = exc
                time.sleep(delay)
        try:
            return callable()
        except voyageai.error.RateLimitError as exc:
            raise exc from last_exc

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        return self._with_retry(
            lambda: self._client.embed(texts, model=self._model, input_type="document").embeddings
        )

    def _encode_query(self, query: str) -> list[float]:
        return self._with_retry(
            lambda: self._client.embed([query], model=self._model, input_type="query").embeddings[0]
        )

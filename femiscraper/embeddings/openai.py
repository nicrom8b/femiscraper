import time

from pydantic import SecretStr

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder, _make_name_safe

_RETRY_DELAYS = [1, 4, 16]


class OpenAIEmbedder(Embedder):
    def __init__(
        self,
        model: str = "text-embedding-3-small",
        dim: int = 1536,
        api_key: SecretStr | None = None,
    ) -> None:
        import openai

        resolved_key = api_key or settings.OPENAI_API_KEY
        if resolved_key is None:
            raise ValueError(
                "OpenAIEmbedder requiere OPENAI_API_KEY. "
                "Pasala como api_key= o configurá OPENAI_API_KEY en .env"
            )

        self.name = model
        self.name_safe = _make_name_safe(model)
        self.dim = dim
        self._model = model
        self._client = openai.OpenAI(api_key=resolved_key.get_secret_value())

    def _with_retry(self, callable):
        import openai

        last_exc = None
        for delay in _RETRY_DELAYS:
            try:
                return callable()
            except openai.RateLimitError as exc:
                last_exc = exc
                time.sleep(delay)
        try:
            return callable()
        except openai.RateLimitError as exc:
            raise exc from last_exc

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        def _call():
            response = self._client.embeddings.create(
                input=texts, model=self._model, dimensions=self.dim
            )
            return [item.embedding for item in response.data]

        return self._with_retry(_call)

    def _encode_query(self, query: str) -> list[float]:
        def _call():
            response = self._client.embeddings.create(
                input=[query], model=self._model, dimensions=self.dim
            )
            return response.data[0].embedding

        return self._with_retry(_call)

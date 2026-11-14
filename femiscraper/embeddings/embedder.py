import re
from abc import ABC, abstractmethod

from femiscraper.embeddings.fragmentos import Tokenizador, TokenizadorPalabras


def _make_name_safe(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)


class Embedder(ABC):
    name: str
    name_safe: str
    dim: int

    @property
    def tokenizador(self) -> Tokenizador:
        """Tokenizador para fragmentar. Por defecto, aproximación por palabras."""
        return TokenizadorPalabras()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._encode_documents(texts)

    def embed_query(self, query: str) -> list[float]:
        return self._encode_query(query)

    @abstractmethod
    def _encode_documents(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def _encode_query(self, query: str) -> list[float]: ...

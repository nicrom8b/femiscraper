import hashlib
import struct

import pytest

from femiscraper.embeddings.embedder import Embedder


class FakeEmbedder(Embedder):
    def __init__(self, dim: int = 768) -> None:
        self.name = "fake"
        self.name_safe = "fake"
        self.dim = dim

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._text_to_vector(t) for t in texts]

    def _encode_query(self, query: str) -> list[float]:
        return self._text_to_vector(query)

    def _text_to_vector(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode()).digest()
        # Repeat digest bytes to cover dim floats (each float is 4 bytes)
        needed_bytes = self.dim * 4
        raw = (digest * (needed_bytes // len(digest) + 1))[:needed_bytes]
        values = struct.unpack(f"{self.dim}f", raw)
        # Normalize to [-1, 1]
        max_abs = max(abs(v) for v in values) or 1.0
        return [v / max_abs for v in values]


@pytest.fixture
def fake_embedder():
    return FakeEmbedder()

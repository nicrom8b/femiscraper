from __future__ import annotations

from collections.abc import Sequence

from rank_bm25 import BM25Okapi


class BM25Index:
    def __init__(self, corpus: Sequence[tuple[int, str]]) -> None:
        self._ids = [doc_id for doc_id, _ in corpus]
        tokenized = [text.lower().split() for _, text in corpus]
        self._bm25 = BM25Okapi(tokenized)

    @property
    def size(self) -> int:
        return len(self._ids)

    def query(self, text: str, top_k: int) -> list[tuple[int, float]]:
        if not text or not text.strip():
            raise ValueError("text no puede estar vacío")
        tokens = text.lower().split()
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            zip(self._ids, scores), key=lambda x: x[1], reverse=True
        )
        return [(doc_id, float(score)) for doc_id, score in ranked[:top_k]]

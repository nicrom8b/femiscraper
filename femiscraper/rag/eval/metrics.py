from __future__ import annotations

import math
from collections.abc import Iterable, Sequence


def mrr(ranking: Sequence[int], relevantes: Iterable[int]) -> float:
    rel_set = set(relevantes)
    if not rel_set:
        return float("nan")
    for i, doc_id in enumerate(ranking):
        if doc_id in rel_set:
            return 1.0 / (i + 1)
    return 0.0


def precision_at_k(ranking: Sequence[int], relevantes: Iterable[int], k: int) -> float:
    if k <= 0:
        raise ValueError("k debe ser > 0")
    rel_set = set(relevantes)
    if not rel_set:
        return float("nan")
    hits = sum(1 for doc_id in ranking[:k] if doc_id in rel_set)
    return hits / k


def recall_at_k(ranking: Sequence[int], relevantes: Iterable[int], k: int) -> float:
    if k <= 0:
        raise ValueError("k debe ser > 0")
    rel_set = set(relevantes)
    if not rel_set:
        return float("nan")
    hits = sum(1 for doc_id in ranking[:k] if doc_id in rel_set)
    return hits / len(rel_set)


def ndcg_at_k(ranking: Sequence[int], relevantes: Iterable[int], k: int) -> float:
    if k <= 0:
        raise ValueError("k debe ser > 0")
    rel_set = set(relevantes)
    if not rel_set:
        return float("nan")

    def dcg(order: Sequence[int]) -> float:
        return sum(
            1.0 / math.log2(i + 2)
            for i, doc_id in enumerate(order[:k])
            if doc_id in rel_set
        )

    actual = dcg(ranking)
    n_ideal = min(len(rel_set), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(n_ideal))
    if idcg == 0:
        return 0.0
    return actual / idcg

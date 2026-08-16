import hashlib
from datetime import date
import pytest

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder
from femiscraper.embeddings.pipeline import EmbeddingPipeline
from femiscraper.storage.repository import NoticiaRepository

from .conftest import FakeEmbedder


class SafeFakeEmbedder(Embedder):
    """FakeEmbedder that always produces valid (NaN-free) unit vectors."""

    def __init__(self, dim: int = 768) -> None:
        self.name = "safe-fake"
        self.name_safe = "safe_fake"
        self.dim = dim

    def _encode_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._to_unit(t) for t in texts]

    def _encode_query(self, query: str) -> list[float]:
        return self._to_unit(query)

    def _to_unit(self, text: str) -> list[float]:
        idx = int(hashlib.sha256(text.encode()).hexdigest(), 16) % self.dim
        v = [0.0] * self.dim
        v[idx] = 1.0
        return v


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _insert_noticia(db_session, make_raw_article, url: str, clasificacion: str):
    repo = NoticiaRepository(db_session)
    _, n = repo.guardar(make_raw_article(
        url=url,
        fuente="test_pipeline",
        fecha=date(2025, 3, 15),
    ))
    if n:
        n.clasificacion = clasificacion
        db_session.flush()
    return n


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_pipeline_procesa_solo_pendientes(db_session, make_raw_article, fake_embedder):
    repo = NoticiaRepository(db_session)

    # femicidio sin embedding → debe procesarse
    _insert_noticia(db_session, make_raw_article, "https://p-test.com/f1", "relevante")
    # tentativa sin embedding → debe procesarse
    _insert_noticia(db_session, make_raw_article, "https://p-test.com/f2", "relevante")
    # irrelevante sin embedding → no debe procesarse
    _insert_noticia(db_session, make_raw_article, "https://p-test.com/f3", "irrelevante")
    # femicidio ya embebida → no debe procesarse
    n4 = _insert_noticia(db_session, make_raw_article, "https://p-test.com/f4", "relevante")
    if n4:
        repo.guardar_embedding(n4.id, [0.0] * settings.EMBEDDING_DIM, "fake")

    pipeline = EmbeddingPipeline(fake_embedder, repo, batch_size=32)
    stats = pipeline.run()

    assert stats.procesadas == 2
    assert stats.fallidas == 0


def test_pipeline_include_unclassified_agrega_sin_clasificar(db_session, make_raw_article):
    # Use SafeFakeEmbedder to avoid NaN vectors from arbitrary production content in the DB
    embedder = SafeFakeEmbedder(dim=settings.EMBEDDING_DIM)
    repo = NoticiaRepository(db_session)

    n_femicidio = _insert_noticia(db_session, make_raw_article, "https://p-incl-safe.com/f1", "relevante")
    n_sin_clas = _insert_noticia(db_session, make_raw_article, "https://p-incl-safe.com/f2", "sin_clasificar")
    assert n_femicidio and n_sin_clas

    # Run without include_unclassified: sin_clasificar should NOT be embedded
    pipeline = EmbeddingPipeline(embedder, repo, batch_size=32)
    pipeline.run(include_unclassified=False)

    db_session.refresh(n_femicidio)
    db_session.refresh(n_sin_clas)
    assert n_femicidio.embedding is not None
    assert n_sin_clas.embedding is None

    # Run with include_unclassified=True: sin_clasificar should now be embedded
    pipeline.run(include_unclassified=True)
    db_session.refresh(n_sin_clas)
    assert n_sin_clas.embedding is not None


def test_pipeline_idempotente(db_session, make_raw_article):
    embedder = SafeFakeEmbedder(dim=settings.EMBEDDING_DIM)
    repo = NoticiaRepository(db_session)

    n = _insert_noticia(db_session, make_raw_article, "https://p-idem-safe.com/f1", "relevante")
    assert n is not None

    pipeline = EmbeddingPipeline(embedder, repo, batch_size=32)
    pipeline.run()

    db_session.refresh(n)
    assert n.embedding is not None

    # Re-run: our specific noticia should not be re-processed (already has embedding)
    count_before = n.embedding_at
    pipeline.run()
    db_session.refresh(n)
    assert n.embedding_at == count_before  # unchanged


def test_pipeline_persiste_embedding_model_y_at(db_session, make_raw_article):
    embedder = SafeFakeEmbedder(dim=settings.EMBEDDING_DIM)
    repo = NoticiaRepository(db_session)

    n = _insert_noticia(db_session, make_raw_article, "https://p-model-safe.com/f1", "relevante")
    assert n is not None

    pipeline = EmbeddingPipeline(embedder, repo, batch_size=32)
    pipeline.run()

    db_session.refresh(n)
    assert n.embedding_model == "safe-fake"
    assert n.embedding_at is not None
    assert n.embedding is not None


def test_pipeline_stats_modelo_refleja_embedder(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    embedder = FakeEmbedder(dim=settings.EMBEDDING_DIM)
    embedder.name = "voyage-3"
    embedder.name_safe = "voyage_3"

    pipeline = EmbeddingPipeline(embedder, repo, batch_size=32)
    stats = pipeline.run()

    assert stats.modelo == "voyage-3"


def test_pipeline_batch_size_respetado(db_session, make_raw_article, fake_embedder):
    repo = NoticiaRepository(db_session)

    for i in range(5):
        _insert_noticia(db_session, make_raw_article, f"https://p-batch.com/f{i}", "relevante")

    call_count = 0
    original = fake_embedder._encode_documents

    def counting_encode(texts):
        nonlocal call_count
        call_count += 1
        return original(texts)

    fake_embedder._encode_documents = counting_encode

    pipeline = EmbeddingPipeline(fake_embedder, repo, batch_size=2)
    stats = pipeline.run()

    assert stats.procesadas == 5
    assert call_count == 3  # batches of 2, 2, 1


def test_pipeline_dim_mismatch_falla_antes_de_invocar_embedder(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    _insert_noticia(db_session, make_raw_article, "https://p-dim.com/f1", "relevante")

    wrong_dim_embedder = FakeEmbedder(dim=settings.EMBEDDING_DIM + 256)

    pipeline = EmbeddingPipeline(wrong_dim_embedder, repo, batch_size=32)

    call_count = 0
    original = wrong_dim_embedder._encode_documents

    def counting_encode(texts):
        nonlocal call_count
        call_count += 1
        return original(texts)

    wrong_dim_embedder._encode_documents = counting_encode

    with pytest.raises(ValueError, match="dim"):
        pipeline.run()

    assert call_count == 0


def test_pipeline_falla_individual_no_aborta(db_session, make_raw_article, fake_embedder):
    repo = NoticiaRepository(db_session)

    n1 = _insert_noticia(db_session, make_raw_article, "https://p-fail.com/f1", "relevante")
    n2 = _insert_noticia(db_session, make_raw_article, "https://p-fail.com/f2", "relevante")
    n3 = _insert_noticia(db_session, make_raw_article, "https://p-fail.com/f3", "relevante")
    assert n1 and n2 and n3

    target_id = n2.id
    original_guardar = repo.guardar_embedding

    def failing_guardar(id_, vector, model):
        if id_ == target_id:
            raise ValueError("forzado para test")
        return original_guardar(id_, vector, model)

    repo.guardar_embedding = failing_guardar

    pipeline = EmbeddingPipeline(fake_embedder, repo, batch_size=32)
    stats = pipeline.run()

    assert stats.procesadas == 2
    assert stats.fallidas == 1


def test_pipeline_falla_embedder_aborta_con_stats_parcial(db_session, make_raw_article, fake_embedder):
    repo = NoticiaRepository(db_session)

    for i in range(5):
        _insert_noticia(db_session, make_raw_article, f"https://p-abort.com/f{i}", "relevante")

    call_count = 0
    original = fake_embedder._encode_documents

    def failing_encode(texts):
        nonlocal call_count
        call_count += 1
        if call_count >= 3:
            raise RuntimeError("simulated rate limit")
        return original(texts)

    fake_embedder._encode_documents = failing_encode

    pipeline = EmbeddingPipeline(fake_embedder, repo, batch_size=2)
    stats = pipeline.run()

    # 2 successful batches (4 noticias), 1 failed batch (1 noticia)
    assert stats.procesadas == 4
    assert stats.fallidas == 1

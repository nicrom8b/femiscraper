"""
Integration tests for the Retriever using a real Postgres DB and a local embedder.

Requires:
- docker compose up -d postgres
- Model pre-downloaded at /tmp/multilingual-e5-base (correr scripts/setup_e5_model.sh)

Run with:  uv run pytest tests/rag/test_integration.py -v -m slow
"""
import os
from datetime import date

import pytest

pytestmark = pytest.mark.skipif(
    not os.path.isdir("/tmp/multilingual-e5-base"),
    reason="falta el modelo e5 en /tmp/multilingual-e5-base (scripts/setup_e5_model.sh)",
)


@pytest.mark.slow
@pytest.mark.integration
def test_retriever_returns_results(db_session, make_raw_article):
    from femiscraper.config import settings
    from femiscraper.embeddings.local import LocalEmbedder
    from femiscraper.rag.retriever import Retriever
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    _, n = repo.guardar(make_raw_article(
        url="https://integration-test.com/1",
        titulo="Femicidio en San Salvador de Jujuy",
        contenido="Una mujer fue víctima de femicidio en San Salvador de Jujuy.",
        fecha=date(2025, 3, 1),
    ))
    if n:
        n.clasificacion = "relevante"
        n.tipo_caso = "femicidio"
        db_session.flush()

    embedder = LocalEmbedder(
        "/tmp/multilingual-e5-base",
        dim=settings.EMBEDDING_DIM,
        passage_prefix="passage: ",
        query_prefix="query: ",
        device="cpu",
    )
    vec = embedder.embed_documents([n.contenido])[0]
    repo.guardar_fragmentos(n.id, [("contenido", vec)], "/tmp/multilingual-e5-base")

    retriever = Retriever(embedder, repo, top_k=5)
    result = retriever.retrieve("femicidio en Jujuy")

    assert result.query == "femicidio en Jujuy"
    assert len(result.docs) >= 1
    assert result.docs[0].rank == 1


@pytest.mark.slow
@pytest.mark.integration
def test_retriever_with_filters(db_session, make_raw_article):
    from femiscraper.config import settings
    from femiscraper.embeddings.local import LocalEmbedder
    from femiscraper.rag.filters import RAGFilters
    from femiscraper.rag.retriever import Retriever
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    embedder = LocalEmbedder(
        "/tmp/multilingual-e5-base",
        dim=settings.EMBEDDING_DIM,
        passage_prefix="passage: ",
        query_prefix="query: ",
        device="cpu",
    )

    for i, fuente in enumerate(["todojujuy", "pregon"]):
        _, n = repo.guardar(make_raw_article(
            url=f"https://integration-filter-test.com/{i}",
            fuente=fuente,
            titulo=f"Femicidio desde {fuente}",
            contenido="Contenido sobre femicidio.",
            fecha=date(2025, 4, 1),
        ))
        if n:
            n.clasificacion = "relevante"
            n.tipo_caso = "femicidio"
            db_session.flush()
            vec = embedder.embed_documents([n.contenido])[0]
            repo.guardar_fragmentos(n.id, [("contenido", vec)], "/tmp/multilingual-e5-base")

    filtros = RAGFilters(fuente=["todojujuy"])
    retriever = Retriever(embedder, repo, top_k=5)
    result = retriever.retrieve("femicidio", filtros=filtros)

    assert all(d.noticia.fuente == "todojujuy" for d in result.docs)


@pytest.mark.slow
@pytest.mark.integration
def test_retriever_empty_results_no_exception(db_session, make_raw_article):
    from femiscraper.config import settings
    from femiscraper.embeddings.local import LocalEmbedder
    from femiscraper.rag.filters import RAGFilters
    from femiscraper.rag.retriever import Retriever
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    embedder = LocalEmbedder(
        "/tmp/multilingual-e5-base",
        dim=settings.EMBEDDING_DIM,
        passage_prefix="passage: ",
        query_prefix="query: ",
        device="cpu",
    )

    filtros = RAGFilters(fuente=["fuente_que_no_existe_xyz"])
    retriever = Retriever(embedder, repo, top_k=5)
    result = retriever.retrieve("femicidio", filtros=filtros)

    assert result.docs == []

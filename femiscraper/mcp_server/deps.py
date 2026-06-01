from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from femiscraper.config import settings
from femiscraper.main import _EMBEDDER_FACTORIES, _make_local_embedder
from femiscraper.rag.retriever import Retriever
from femiscraper.storage.db import SessionLocal
from femiscraper.storage.repository import NoticiaRepository


def get_session_factory() -> sessionmaker[Session]:
    return SessionLocal


def build_retriever(
    model: str | None = None,
    session_factory: Callable[[], Session] = SessionLocal,
) -> Retriever:
    modelo = model or settings.EMBEDDING_MODEL
    local_models = {
        "intfloat/multilingual-e5-base": dict(passage_prefix="passage: ", query_prefix="query: "),
        "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": {},
        "hiiamsid/sentence_similarity_spanish_es": {},
    }
    if modelo in local_models:
        embedder = _make_local_embedder(
            modelo,
            dim=settings.EMBEDDING_DIM,
            device="cpu",
            **local_models[modelo],
        )
    elif modelo in _EMBEDDER_FACTORIES:
        embedder = _EMBEDDER_FACTORIES[modelo]()
    else:
        embedder = _make_local_embedder(
            modelo,
            dim=settings.EMBEDDING_DIM,
            passage_prefix="passage: ",
            query_prefix="query: ",
            device="cpu",
        )
    session = session_factory()
    return Retriever(embedder, NoticiaRepository(session))

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from femiscraper.config import settings
from femiscraper.scrapers.base import RawArticle


@pytest.fixture(scope="session")
def engine():
    return create_engine(settings.DB_URL, echo=False, pool_pre_ping=True)


@pytest.fixture
def db_session(engine):
    """Postgres real; rollback limpia los cambios de cada test.

    Disable HNSW index scans per session so tests work correctly with
    uncommitted rows even when migration 0003_hnsw_index is applied.
    """
    from sqlalchemy import text

    with Session(engine, expire_on_commit=False) as session:
        session.execute(text("SET LOCAL enable_indexscan = off"))
        yield session
        session.rollback()


@pytest.fixture
def make_raw_article():
    def _factory(**overrides: object) -> RawArticle:
        defaults = {
            "url": "https://example.com/noticia-test",
            "titulo": "Femicidio en Jujuy",
            "contenido": "Contenido de prueba del artículo.",
            "contenido_crudo": "<p>Contenido de prueba del artículo.</p>",
            "fecha": date(2025, 3, 15),
            "fuente": "test",
        }
        defaults.update(overrides)
        return RawArticle(**defaults)

    return _factory

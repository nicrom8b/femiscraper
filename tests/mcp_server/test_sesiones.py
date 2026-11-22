"""El MCP no deja transacciones abiertas entre requests.

Regresión del 2026-11-22: `buscar_noticias` reutilizaba una sesión creada al
arrancar y la dejaba `idle in transaction` con un lock sobre `noticias`. La
migración 0011 quedó esperando ese lock en producción.
"""
import asyncio
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from femiscraper.config import settings
from femiscraper.mcp_server import server
from femiscraper.rag.retriever import Retriever
from femiscraper.storage.repository import NoticiaRepository


class _EmbedderFijo:
    name = "fake"

    def embed_query(self, query):
        return [0.01] * settings.EMBEDDING_DIM


@pytest.fixture
def factory_rastreable():
    """Session factory sobre un engine propio, identificable en pg_stat_activity."""
    app = f"test-mcp-{uuid.uuid4().hex[:8]}"
    engine = create_engine(settings.DB_URL, connect_args={"application_name": app})
    yield sessionmaker(bind=engine, expire_on_commit=False), app
    engine.dispose()


def _en_transaccion(app: str) -> int:
    with create_engine(settings.DB_URL).connect() as conn:
        return conn.execute(
            text(
                "select count(*) from pg_stat_activity "
                "where application_name = :app and state like 'idle in transaction%'"
            ),
            {"app": app},
        ).scalar_one()


def test_buscar_noticias_no_deja_transaccion_abierta(monkeypatch, factory_rastreable):
    factory, app = factory_rastreable
    # Como en el lifespan: el Retriever se arma una vez, al arrancar.
    retriever = Retriever(_EmbedderFijo(), NoticiaRepository(factory()))
    monkeypatch.setattr(server.state, "session_factory", factory)
    monkeypatch.setattr(server.state, "retriever", retriever)

    asyncio.run(server.buscar_noticias("femicidio", top_k=3))

    assert _en_transaccion(app) == 0


def test_buscar_noticias_usa_una_sesion_por_request(monkeypatch, make_noticia):
    sesiones = []

    class Sesion:
        def __enter__(self):
            sesiones.append(self)
            return self

        def __exit__(self, *exc):
            self.cerrada = True
            return False

    class RetrieverFalso:
        def con_repo(self, repo):
            self.repo = repo
            return self

        def retrieve(self, query, filtros=None, top_k=None):
            from femiscraper.rag.retriever import RetrievalResult

            assert not getattr(self.repo._session, "cerrada", False)
            return RetrievalResult([], query, "fake", filtros, 1)

    monkeypatch.setattr(server.state, "session_factory", Sesion)
    monkeypatch.setattr(server.state, "retriever", RetrieverFalso())

    asyncio.run(server.buscar_noticias("uno"))
    asyncio.run(server.buscar_noticias("dos"))

    assert len(sesiones) == 2
    assert all(s.cerrada for s in sesiones)


def test_las_otras_tools_no_dejan_transaccion_abierta(monkeypatch, factory_rastreable):
    factory, app = factory_rastreable
    monkeypatch.setattr(server.state, "session_factory", factory)

    asyncio.run(server.estadisticas())
    asyncio.run(server.buscar_texto("femicidio", limit=2))
    asyncio.run(server.listar_por_filtros(limit=2))

    assert _en_transaccion(app) == 0

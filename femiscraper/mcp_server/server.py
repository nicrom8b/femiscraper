from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any

from loguru import logger
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import Request
from starlette.responses import JSONResponse

from femiscraper.config import settings
from femiscraper.mcp_server.deps import build_retriever, get_session_factory
from femiscraper.mcp_server.schemas import (
    BusquedaResult,
    EstadisticasOut,
    ListaResult,
    NoticiaCompleta,
    NoticiaSnippet,
    NoticiaSnippetRanked,
)
from femiscraper.rag.filters import CLASIFICACIONES_VALIDAS, RAGFilters
from femiscraper.storage.repository import NoticiaRepository


@dataclass
class MCPState:
    retriever: Any | None = None
    session_factory: Any | None = None
    ready: bool = False


state = MCPState()


@asynccontextmanager
async def lifespan(server: FastMCP):
    state.ready = False
    state.session_factory = get_session_factory()
    state.retriever = build_retriever(session_factory=state.session_factory)
    state.ready = True
    try:
        yield state
    finally:
        state.ready = False


mcp = FastMCP(
    "femiscraper",
    host=settings.MCP_HOST,
    port=settings.MCP_PORT,
    streamable_http_path=settings.MCP_PATH,
)


def _snippet(noticia) -> str:
    return (noticia.contenido or noticia.titulo or "")[:500]


def _map_snippet(noticia) -> NoticiaSnippet:
    return NoticiaSnippet(
        id=noticia.id,
        titulo=noticia.titulo,
        fuente=noticia.fuente,
        fecha=noticia.fecha,
        url=noticia.url,
        clasificacion=noticia.clasificacion,
        snippet=_snippet(noticia),
    )


def _tool_error(exc: Exception) -> ToolError:
    if isinstance(exc, ValueError):
        return ToolError(str(exc))
    logger.exception("error inesperado en tool MCP")
    return ToolError("error interno del servidor")


def _repo() -> NoticiaRepository:
    if state.session_factory is None:
        state.session_factory = get_session_factory()
    return NoticiaRepository(state.session_factory())


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    if state.ready and state.retriever is not None:
        return JSONResponse({"status": "ok"}, status_code=200)
    return JSONResponse({"status": "starting"}, status_code=503)


@mcp.tool()
async def buscar_noticias(
    query: str,
    top_k: int = 5,
    clasificacion: list[str] | None = None,
    fuente: list[str] | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> BusquedaResult:
    try:
        if not query or not query.strip():
            raise ValueError("query no puede estar vacio")
        if state.retriever is None:
            raise ToolError("servidor inicializando")
        filtros = RAGFilters(
            clasificacion=clasificacion,
            fuente=fuente,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
        )
        original_top_k = state.retriever._top_k
        state.retriever._top_k = top_k
        try:
            result = await asyncio.to_thread(state.retriever.retrieve, query, filtros)
        finally:
            state.retriever._top_k = original_top_k
        docs = [
            NoticiaSnippetRanked(
                **_map_snippet(doc.noticia).model_dump(),
                rank=doc.rank,
                distancia=doc.distancia,
            )
            for doc in result.docs
        ]
        return BusquedaResult(
            query=result.query,
            embedder_model=result.embedder_model,
            duracion_ms=result.duracion_ms,
            n_resultados=len(docs),
            docs=docs,
        )
    except ToolError:
        raise
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@mcp.tool()
async def consultar_caso(id: int) -> NoticiaCompleta:
    try:
        with state.session_factory() as session:
            repo = NoticiaRepository(session)
            noticia = repo.obtener_por_id(id)
            if noticia is None:
                raise ToolError(f"noticia con id={id} no existe")
            return NoticiaCompleta(
                **_map_snippet(noticia).model_dump(),
                contenido=noticia.contenido,
                departamento=noticia.departamento,
                score_clasificacion=noticia.score_clasificacion,
                victimas=noticia.victimas,
                agresores=noticia.agresores,
                lugares=noticia.lugares,
            )
    except ToolError:
        raise
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@mcp.tool()
async def estadisticas(
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> EstadisticasOut:
    try:
        with state.session_factory() as session:
            repo = NoticiaRepository(session)
            result = repo.agregados(fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
        return EstadisticasOut(
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            **result,
        )
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@mcp.tool()
async def listar_por_filtros(
    fuente: str | None = None,
    departamento: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    clasificacion: list[str] | None = None,
    limit: int = 50,
) -> ListaResult:
    try:
        if clasificacion is not None:
            invalidas = set(clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(f"clasificaciones invalidas: {invalidas}")
        with state.session_factory() as session:
            repo = NoticiaRepository(session)
            noticias = repo.listar_por_filtros(
                fuente=fuente,
                departamento=departamento,
                fecha_desde=fecha_desde,
                fecha_hasta=fecha_hasta,
                clasificacion=clasificacion,
                limit=limit,
            )
            docs = [_map_snippet(n) for n in noticias]
        return ListaResult(total=len(docs), docs=docs)
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@mcp.tool()
async def buscar_texto(termino: str, limit: int = 20) -> ListaResult:
    try:
        if not termino or not termino.strip():
            raise ValueError("termino no puede estar vacío")
        with state.session_factory() as session:
            repo = NoticiaRepository(session)
            noticias = repo.buscar_texto(termino, limit=limit)
            docs = [_map_snippet(n) for n in noticias]
        return ListaResult(total=len(docs), docs=docs)
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@asynccontextmanager
async def asgi_lifespan(_):
    async with mcp.session_manager.run():
        async with lifespan(mcp):
            yield


app = mcp.streamable_http_app()
app.router.lifespan_context = asgi_lifespan

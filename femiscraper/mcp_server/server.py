from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any

from loguru import logger
from mcp.server.fastmcp import Context, FastMCP  # noqa: F401 - Context resuelve el `ctx` de las tools
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy.exc import SQLAlchemyError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from femiscraper.config import settings
from femiscraper.mcp_server.acceso import consulta_registrada
from femiscraper.mcp_server.deps import build_retriever, get_session_factory
from femiscraper.mcp_server.schemas import (
    BusquedaResult,
    EstadisticasOut,
    ListaPaginadaResult,
    ListaResult,
    NoticiaCompleta,
    NoticiaSnippet,
    NoticiaSnippetRanked,
)
from femiscraper.rag.filters import CLASIFICACIONES_VALIDAS, RAGFilters, validar_tipo_caso
from femiscraper.rag.retriever import validar_top_k
from femiscraper.storage.repository import ConsultaMcpRepository, NoticiaRepository


@dataclass
class MCPState:
    retriever: Any | None = None
    session_factory: Any | None = None
    # Guarda una fila de `mcp_consultas`; None = sin registro (tests, CLI).
    registro: Any | None = None
    ready: bool = False


state = MCPState()


@asynccontextmanager
async def lifespan(server: FastMCP):
    state.ready = False
    state.session_factory = get_session_factory()
    state.retriever = build_retriever(session_factory=state.session_factory)
    state.registro = _registro_en_base(state.session_factory)
    state.ready = True
    try:
        yield state
    finally:
        state.ready = False


def _registro_en_base(session_factory):
    def guardar(fila: dict) -> None:
        with session_factory() as session:
            ConsultaMcpRepository(session).guardar(fila)
            session.commit()

    return guardar


INSTRUCCIONES = """Corpus de Siempre Vivas: noticias sobre femicidios y violencia de género publicadas por medios digitales de Jujuy (Argentina), clasificadas. Cada resultado es una nota periodística, no un caso: el mismo hecho aparece en varias notas.

Al usar estos datos:
- Citá el medio y la fecha de cada nota, con su URL.
- Nombrá a las víctimas como personas, no como "el caso", y sin detalles morbosos del crimen.
- Advertí sobre el subregistro: el corpus refleja lo que publicaron los medios, no todos los hechos.
- No presentes como jujeño un hecho marcado `fuera_de_jujuy: true`.

Acceso público y sin registro, con límite de uso. Proyecto Siempre Vivas: https://siempre-vivas.com"""


mcp = FastMCP(
    "femiscraper",
    instructions=INSTRUCCIONES,
    host=settings.MCP_HOST,
    port=settings.MCP_PORT,
    streamable_http_path=settings.MCP_PATH,
    # Protección contra DNS rebinding: solo los hosts por los que se llega al MCP.
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=settings.MCP_HOSTS_PERMITIDOS,
    ),
)

# Cada tool aplica el acceso público y registra la llamada (ver acceso.py).
registrada = consulta_registrada(lambda: state.registro)


# En un listado el agente enumera decenas de notas: alcanza con el arranque de
# cada una para identificar el hecho; el detalle va por consultar_caso.
SNIPPET_LISTADO = 200
MAX_LIMIT_LISTADO = 200


def _snippet(noticia, max_chars: int = 500) -> str:
    return (noticia.contenido or noticia.titulo or "")[:max_chars]


def _map_snippet(noticia, max_chars: int = 500) -> NoticiaSnippet:
    return NoticiaSnippet(
        id=noticia.id,
        titulo=noticia.titulo,
        fuente=noticia.fuente,
        fecha=noticia.fecha,
        url=noticia.url,
        clasificacion=noticia.clasificacion,
        tipo_caso=noticia.tipo_caso,
        # NULL en las etiquetas manuales: no están en duda.
        requiere_revision=bool(noticia.requiere_revision),
        fuera_de_jujuy=getattr(noticia, "fuera_de_jujuy", None),
        snippet=_snippet(noticia, max_chars),
    )


def _tool_error(exc: Exception) -> ToolError:
    if isinstance(exc, ValueError):
        return ToolError(str(exc))
    logger.exception("error inesperado en tool MCP")
    return ToolError("error interno del servidor")


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    if state.ready and state.retriever is not None:
        return JSONResponse({"status": "ok"}, status_code=200)
    return JSONResponse({"status": "starting"}, status_code=503)


def _buscar(query: str, filtros: RAGFilters, top_k: int):
    """Una sesión por request, cerrada al terminar (sin transacción abierta)."""
    with state.session_factory() as session:
        result = state.retriever.con_repo(NoticiaRepository(session)).retrieve(
            query, filtros, top_k
        )
        docs = [
            NoticiaSnippetRanked(
                **_map_snippet(doc.noticia).model_dump(),
                rank=doc.rank,
                distancia=doc.distancia,
            )
            for doc in result.docs
        ]
    return result, docs


@mcp.tool()
@registrada
async def buscar_noticias(
    query: str,
    top_k: int = 5,
    clasificacion: list[str] | None = None,
    fuente: list[str] | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    tipo_caso: list[str] | None = None,
    fuera_de_jujuy: bool | None = None,
) -> BusquedaResult:
    """Búsqueda semántica: las `top_k` noticias más parecidas a `query`, por significado.

    Sirve para un caso puntual (nombre de la víctima, lugar, hecho) o un tema.
    NO sirve para enumerar todos los casos de un período: devuelve solo las
    `top_k` más parecidas (máximo 100) y no dice cuántas más hay. Para eso usá
    `listar_por_filtros` con `tipo_caso` y fechas.

    Filtros opcionales: `clasificacion` (relevante, irrelevante, sin_clasificar),
    `fuente` (medios), `fecha_desde`/`fecha_hasta` (AAAA-MM-DD) y `tipo_caso`:
    - femicidio: la nota trata un femicidio consumado.
    - tentativa: intento de femicidio, la víctima sobrevivió.
    - contexto: violencia de género sin muerte ni intento (marchas, juicios de
      otras provincias, políticas, estadísticas).
    Para preguntas sobre casos usá `tipo_caso: ["femicidio", "tentativa"]`. Sin
    `tipo_caso` no se filtra por tipo.

    `fuera_de_jujuy`: los medios jujeños también cubren hechos de otras
    provincias y esas notas están en el corpus, marcadas. Con `false` se
    excluyen (quedan las de Jujuy y las que no se pudo determinar); con `true`
    vienen solo las de otras provincias; sin valor no se filtra. Para preguntas
    sobre Jujuy usá `fuera_de_jujuy: false`. Cada nota trae su propio
    `fuera_de_jujuy` (`true`, `false` o `null` si no se pudo determinar): no
    presentes como jujeño un hecho marcado `true`.

    Cada resultado es una nota periodística, no un caso: el mismo hecho aparece
    en varias notas. `requiere_revision: true` marca una clasificación dudosa
    (presentala como "posible femicidio, en revisión"); `tipo_caso: null` con
    `requiere_revision: true` es una nota que el modelo no pudo clasificar.
    """
    try:
        if not query or not query.strip():
            raise ValueError("query no puede estar vacio")
        if state.retriever is None:
            raise ToolError("servidor inicializando")
        validar_top_k(top_k)
        filtros = RAGFilters(
            clasificacion=clasificacion,
            fuente=fuente,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            tipo_caso=tipo_caso,
            fuera_de_jujuy=fuera_de_jujuy,
        )
        result, docs = await asyncio.to_thread(_buscar, query, filtros, top_k)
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
@registrada
async def consultar_caso(id: int) -> NoticiaCompleta:
    """Detalle de una noticia por su `id` (el que devuelven las otras tools).

    Trae el texto completo y lo extraído de la nota: departamento, víctimas,
    agresores y lugares (pueden venir vacíos). Usala para profundizar en una
    nota puntual después de una búsqueda o un listado.
    """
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
@registrada
async def estadisticas(
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> EstadisticasOut:
    """Cantidad de noticias del corpus por clasificación, fuente y departamento.

    `por_jurisdiccion` reparte las notas relevantes según el lugar del hecho:
    `fuera_de_jujuy` (otras provincias), `en_jujuy` y `sin_determinar`.

    Cuenta notas, no casos: un mismo femicidio suele tener muchas notas, así
    que estos números NO son cantidades de femicidios ni de víctimas. Usala para
    describir el corpus (cobertura por medio o por período), nunca para
    responder "cuántos femicidios hubo".
    """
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
@registrada
async def listar_por_filtros(
    fuente: str | None = None,
    departamento: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    clasificacion: list[str] | None = None,
    tipo_caso: list[str] | None = None,
    limit: int = 50,
    offset: int = 0,
    fuera_de_jujuy: bool | None = None,
) -> ListaPaginadaResult:
    """Lista noticias por metadatos, de la más reciente a la más vieja.

    Es la tool para enumerar los casos de un período: por ejemplo, femicidios
    de 2022 → `tipo_caso=["femicidio"], fecha_desde="2022-01-01",
    fecha_hasta="2022-12-31", limit=200`. Una o dos llamadas alcanzan; no
    partas el período en meses.

    `total` es la cantidad de notas que cumplen los filtros en todo el corpus y
    `hay_mas: true` indica que quedan más: pedilas con `offset` (= offset +
    n_resultados). Con `hay_mas: false` el listado está completo.

    `tipo_caso` (femicidio, tentativa, contexto) incluye también las notas que
    el modelo no pudo clasificar (`tipo_caso: null`, `requiere_revision: true`):
    son posibles casos en revisión. `requiere_revision: true` en cualquier nota
    marca una clasificación dudosa. `departamento` es exacto y falta en la
    mayoría de las notas: no lo uses para preguntas sobre toda la provincia.
    `fuente` es un medio; `clasificacion`: relevante, irrelevante, sin_clasificar.

    `fuera_de_jujuy`: el corpus incluye, marcadas, notas sobre hechos de otras
    provincias. Para enumerar casos de Jujuy pasá `fuera_de_jujuy=false`
    (excluye las de otras provincias y conserva las que no se pudo determinar);
    `true` devuelve solo las de otras provincias; sin valor no filtra.

    Son notas, no casos: el mismo hecho aparece en varias notas y en varios
    medios. Agrupalas por víctima y fecha antes de responder, y no conviertas
    `total` en una cantidad de femicidios. `limit` va de 1 a 200; el snippet
    trae solo el comienzo de la nota (el texto completo, con `consultar_caso`).
    """
    try:
        if clasificacion is not None:
            invalidas = set(clasificacion) - CLASIFICACIONES_VALIDAS
            if invalidas:
                raise ValueError(f"clasificaciones invalidas: {invalidas}")
        if tipo_caso is not None:
            validar_tipo_caso(tipo_caso)
        if not (1 <= limit <= MAX_LIMIT_LISTADO):
            raise ValueError(f"limit debe estar en [1, {MAX_LIMIT_LISTADO}], recibido: {limit}")
        if offset < 0:
            raise ValueError(f"offset no puede ser negativo, recibido: {offset}")
        filtros = dict(
            fuente=fuente,
            departamento=departamento,
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            clasificacion=clasificacion,
            tipo_caso=tipo_caso,
            fuera_de_jujuy=fuera_de_jujuy,
        )
        with state.session_factory() as session:
            repo = NoticiaRepository(session)
            total = repo.contar_por_filtros(**filtros)
            noticias = repo.listar_por_filtros(**filtros, limit=limit, offset=offset)
            docs = [_map_snippet(n, SNIPPET_LISTADO) for n in noticias]
        return ListaPaginadaResult(
            total=total,
            offset=offset,
            n_resultados=len(docs),
            hay_mas=offset + len(docs) < total,
            docs=docs,
        )
    except (ValueError, SQLAlchemyError) as exc:
        raise _tool_error(exc) from exc


@mcp.tool()
@registrada
async def buscar_texto(termino: str, limit: int = 20) -> ListaResult:
    """Búsqueda literal de `termino` en el título y el texto de las noticias.

    Útil para nombres propios o expresiones exactas (por ejemplo, el nombre de
    una víctima) que la búsqueda semántica puede no priorizar. Devuelve hasta
    `limit` notas, sin orden de relevancia.
    """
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

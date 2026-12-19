"""Acceso público al MCP: origen, límite de uso y registro de cada llamada.

El MCP se publica en `mcp.siempre-vivas.com` sin autenticación (change
`mcp-publico`). Caddy agrega `X-Siempre-Vivas-Origen: publico` a todo lo que
entra por el subdominio; el chatbot llega por la red Docker interna sin ese
header. Sobre lo público se aplica:

- un límite de llamadas a tools por cliente (por minuto y por hora);
- un tope de `buscar_noticias` simultáneas, que calculan embeddings en CPU;
- un registro de cada llamada, con la IP seudonimizada (nunca la IP).

El chatbot (`interno`) no tiene límite, pero también se registra, para comparar
el uso público con el del chatbot.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import hmac
import inspect
import time
import typing
import weakref
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timezone
from typing import Any

from loguru import logger
from mcp.server.fastmcp import Context
from mcp.server.fastmcp.exceptions import ToolError

from femiscraper.config import settings

HEADER_ORIGEN = "x-siempre-vivas-origen"
MAX_CHARS_ARGUMENTO = 300
# Cuánto espera una búsqueda pública un lugar antes de fallar como "ocupado".
ESPERA_BUSQUEDA_S = 30.0
TOOLS_CON_EMBEDDINGS = frozenset({"buscar_noticias"})


# --- origen e identidad -------------------------------------------------------


def origen_de(headers: Any) -> tuple[str, str | None]:
    """Devuelve (origen, ip). La IP solo se informa para el origen público.

    `X-Forwarded-For` lo pone Caddy con la IP real (el DNS no pasa por el
    proxy de Cloudflare); se toma la primera dirección.
    """
    if not headers or headers.get(HEADER_ORIGEN) != "publico":
        return "interno", None
    reenviada = headers.get("x-forwarded-for") or ""
    ip = reenviada.split(",")[0].strip()
    return "publico", ip or "desconocida"


def seudonimo(ip: str, dia: date, sal: str) -> str:
    """HMAC-SHA256 de la IP con una sal diaria, recortado a 16 caracteres hex.

    El mismo cliente se reconoce dentro del día pero no entre días, y la IP no
    se puede recuperar sin el secreto.
    """
    clave = f"{sal}{dia.isoformat()}".encode()
    return hmac.new(clave, ip.encode(), hashlib.sha256).hexdigest()[:16]


def sal_ip() -> str | None:
    secreto = settings.MCP_SAL_IP
    return secreto.get_secret_value() if secreto else None


# --- límite de uso --------------------------------------------------------------


class Limitador:
    """Ventanas deslizantes por cliente: N llamadas por minuto y M por hora.

    En memoria: el MCP es un solo proceso uvicorn. Si se reinicia, los
    contadores vuelven a cero (aceptable).
    """

    def __init__(self, por_minuto: int, por_hora: int):
        self.por_minuto = por_minuto
        self.por_hora = por_hora
        self._llamadas: dict[str, deque[float]] = {}

    def registrar(self, cliente: str, ahora: float | None = None) -> float | None:
        """Cuenta una llamada; devuelve los segundos de espera si se pasa del límite.

        Una llamada rechazada no consume cupo.
        """
        ahora = time.monotonic() if ahora is None else ahora
        llamadas = self._llamadas.setdefault(cliente, deque())
        while llamadas and ahora - llamadas[0] >= 3600:
            llamadas.popleft()

        if len(llamadas) >= self.por_hora:
            return llamadas[0] + 3600 - ahora
        ultimo_minuto = [t for t in llamadas if ahora - t < 60]
        if len(ultimo_minuto) >= self.por_minuto:
            return ultimo_minuto[0] + 60 - ahora

        llamadas.append(ahora)
        self._limpiar(ahora)
        return None

    def _limpiar(self, ahora: float) -> None:
        if len(self._llamadas) < 1000:
            return
        for cliente in [c for c, ts in self._llamadas.items() if not ts or ahora - ts[-1] >= 3600]:
            del self._llamadas[cliente]


limitador = Limitador(settings.MCP_LIMITE_POR_MINUTO, settings.MCP_LIMITE_POR_HORA)

# Un semáforo por event loop (en producción hay uno; los tests usan varios).
_busquedas: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    weakref.WeakKeyDictionary()
)


def _semaforo_busquedas() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _busquedas.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(settings.MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS)
        _busquedas[loop] = sem
    return sem


# --- registro ---------------------------------------------------------------------


def recortar(valor: Any) -> Any:
    """Copia JSON-serializable de los argumentos, con strings largos recortados."""
    if isinstance(valor, str):
        return valor if len(valor) <= MAX_CHARS_ARGUMENTO else valor[:MAX_CHARS_ARGUMENTO] + "…"
    if isinstance(valor, dict):
        return {str(k): recortar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [recortar(v) for v in valor]
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    if valor is None or isinstance(valor, (bool, int, float)):
        return valor
    return recortar(str(valor))


def _n_resultados(resultado: Any) -> int | None:
    n = getattr(resultado, "n_resultados", None)
    if isinstance(n, int):
        return n
    docs = getattr(resultado, "docs", None)
    if isinstance(docs, list):
        return len(docs)
    if hasattr(resultado, "contenido"):  # NoticiaCompleta
        return 1
    return None


def _cliente(ctx: Any) -> str | None:
    try:
        info = ctx.session.client_params.clientInfo
    except AttributeError:
        return None
    if info is None:
        return None
    return f"{info.name}/{info.version}"[:100]


def _headers(ctx: Any) -> Any:
    try:
        request = ctx.request_context.request
    except (AttributeError, ValueError):
        # Fuera de un request HTTP (tests, llamadas directas).
        return None
    return getattr(request, "headers", None)


async def _guardar(registro: Callable[[dict], None] | None, fila: dict) -> None:
    if registro is None:
        return
    try:
        await asyncio.to_thread(registro, fila)
    except Exception:  # noqa: BLE001 - el registro nunca rompe la tool
        logger.exception("no se pudo registrar la consulta MCP")


def consulta_registrada(
    obtener_registro: Callable[[], Callable[[dict], None] | None],
) -> Callable[[Callable[..., Awaitable[Any]]], Callable[..., Awaitable[Any]]]:
    """Decorador para las tools: aplica el acceso público y registra la llamada.

    Agrega un parámetro `ctx: Context` (FastMCP lo inyecta y lo saca del
    schema, así que el contrato de la tool no cambia). Llamada sin `ctx`
    (tests, uso directo) cuenta como `interno`.
    """

    def decorar(tool: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        nombre = tool.__name__
        firma = inspect.signature(tool)

        @functools.wraps(tool)
        async def envoltorio(*args: Any, ctx: Context | None = None, **kwargs: Any) -> Any:
            origen, ip = origen_de(_headers(ctx))
            headers = _headers(ctx) or {}
            argumentos = firma.bind(*args, **kwargs)
            argumentos.apply_defaults()
            fila: dict[str, Any] = {
                "origen": origen,
                "tool": nombre,
                "argumentos": recortar(dict(argumentos.arguments)),
                "n_resultados": None,
                "duracion_ms": 0,
                "error": False,
                "error_msg": None,
                "cliente": _cliente(ctx),
                "sesion": (headers.get("mcp-session-id") or None) if headers else None,
                "identidad": None,
            }
            registro = obtener_registro()
            inicio = time.monotonic()

            try:
                if origen == "publico":
                    sal = sal_ip()
                    if not sal:
                        logger.error("MCP_SAL_IP no configurada: se rechaza una llamada pública")
                        raise ToolError("El acceso público no está disponible en este momento.")
                    fila["identidad"] = seudonimo(ip, datetime.now(timezone.utc).date(), sal)
                    espera = limitador.registrar(fila["identidad"])
                    if espera is not None:
                        fila["error"], fila["error_msg"] = True, "limite"
                        raise ToolError(
                            f"Se alcanzó el límite de uso público ({limitador.por_minuto} "
                            f"consultas por minuto y {limitador.por_hora} por hora). "
                            f"Probá de nuevo en {int(espera) + 1} segundos."
                        )

                if origen == "publico" and nombre in TOOLS_CON_EMBEDDINGS:
                    sem = _semaforo_busquedas()
                    try:
                        await asyncio.wait_for(sem.acquire(), ESPERA_BUSQUEDA_S)
                    except TimeoutError:
                        fila["error"], fila["error_msg"] = True, "ocupado"
                        raise ToolError(
                            "El servicio está ocupado con otras búsquedas. "
                            "Probá de nuevo en unos segundos."
                        ) from None
                    try:
                        resultado = await tool(*args, **kwargs)
                    finally:
                        sem.release()
                else:
                    resultado = await tool(*args, **kwargs)

                fila["n_resultados"] = _n_resultados(resultado)
                return resultado
            except Exception as exc:
                if not fila["error"]:
                    fila["error"], fila["error_msg"] = True, str(exc)[:300]
                raise
            finally:
                fila["duracion_ms"] = int((time.monotonic() - inicio) * 1000)
                await _guardar(registro, fila)

        # Firma visible para FastMCP: la de la tool más `ctx` (keyword-only). Las
        # anotaciones se resuelven acá, contra el módulo de la tool: FastMCP las
        # evaluaría con los globals de este módulo y no encontraría sus tipos.
        tipos = typing.get_type_hints(tool)
        parametros = [
            p.replace(annotation=tipos.get(p.name, p.annotation)) for p in firma.parameters.values()
        ] + [
            inspect.Parameter(
                "ctx", inspect.Parameter.KEYWORD_ONLY, default=None, annotation=Context | None
            )
        ]
        envoltorio.__signature__ = firma.replace(  # type: ignore[attr-defined]
            parameters=parametros, return_annotation=tipos.get("return", firma.return_annotation)
        )
        envoltorio.__annotations__ = {**tipos, "ctx": Context | None}
        return envoltorio

    return decorar

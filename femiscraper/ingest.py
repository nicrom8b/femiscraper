from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

INGEST_LOCK_KEY = 764_301_001

Stage = tuple[str, Callable[[], dict[str, int]]]
LockFactory = Callable[[], AbstractContextManager[bool]]


@dataclass
class StageResult:
    nombre: str
    ok: bool
    intentos: int
    duracion_s: float
    detalle: dict[str, int]
    # Problemas que no hacen fallar la etapa (p.ej. un medio caído en `scrape`).
    avisos: list[str] = field(default_factory=list)


@dataclass
class IngestStats:
    stages: list[StageResult] = field(default_factory=list)
    skipped: bool = False
    duracion_total_s: float = 0.0

    @property
    def ok(self) -> bool:
        return all(stage.ok for stage in self.stages)

    @property
    def avisos(self) -> list[str]:
        return [aviso for stage in self.stages for aviso in stage.avisos]


class IngestPipeline:
    def __init__(
        self,
        stages: list[Stage],
        retries: int = 1,
        backoff_base: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        lock_factory: LockFactory | None = None,
    ) -> None:
        self._stages = stages
        self._retries = retries
        self._backoff_base = backoff_base
        self._sleep = sleep
        self._lock_factory = lock_factory

    def run(self) -> IngestStats:
        if self._lock_factory is None:
            return self._run_stages()

        with self._lock_factory() as acquired:
            if not acquired:
                logger.info("Ingesta en curso detectada (lock ocupado) — skip.")
                return IngestStats(stages=[], skipped=True, duracion_total_s=0.0)
            return self._run_stages()

    def _run_stages(self) -> IngestStats:
        t0 = time.monotonic()
        stage_results: list[StageResult] = []

        for nombre, stage in self._stages:
            result = self._run_stage_with_retry(nombre, stage)
            stage_results.append(result)
            if not result.ok:
                break

        return IngestStats(
            stages=stage_results,
            skipped=False,
            duracion_total_s=time.monotonic() - t0,
        )

    def _run_stage_with_retry(self, nombre: str, stage: Callable[[], dict[str, int]]) -> StageResult:
        t0 = time.monotonic()
        intentos = 0
        max_intentos = self._retries + 1

        while True:
            intentos += 1
            try:
                detalle = dict(stage())
                avisos = list(detalle.pop("avisos", []))
                return StageResult(
                    nombre=nombre,
                    ok=True,
                    intentos=intentos,
                    duracion_s=time.monotonic() - t0,
                    detalle=detalle,
                    avisos=avisos,
                )
            except (KeyboardInterrupt, SystemExit):
                raise
            except Exception:
                logger.exception("Fallo en stage '%s' (intento %d/%d)", nombre, intentos, max_intentos)
                if intentos >= max_intentos:
                    return StageResult(
                        nombre=nombre,
                        ok=False,
                        intentos=intentos,
                        duracion_s=time.monotonic() - t0,
                        detalle={},
                    )
                self._sleep(self._backoff_base * (2 ** (intentos - 1)))


def format_resumen(stats: IngestStats) -> str:
    lines = ["INGEST RESUMEN"]
    for stage in stats.stages:
        estado = "ok" if stage.ok else "FALLO"
        detalle_str = ", ".join(f"{v} {k}" for k, v in stage.detalle.items())
        lines.append(
            f"  {stage.nombre}: {estado}  intentos={stage.intentos}  {detalle_str}  ({stage.duracion_s:.1f}s)"
        )
        lines.extend(f"    AVISO {aviso}" for aviso in stage.avisos)
    estado_total = "ok" if stats.ok else "FALLO"
    if stats.ok and stats.avisos:
        estado_total = f"ok con avisos ({len(stats.avisos)})"
    lines.append(f"  TOTAL: {estado_total}  ({stats.duracion_total_s:.1f}s)")
    return "\n".join(lines)


@contextmanager
def advisory_lock(engine: Engine, key: int = INGEST_LOCK_KEY) -> Iterator[bool]:
    """Session-level pg_try_advisory_lock en una conexión dedicada.

    No bloqueante: si el lock está tomado devuelve False de inmediato. La
    conexión vive lo que dura el `with`; al salir se libera explícitamente
    y se cierra — si el proceso muere antes, Postgres libera el lock igual
    al cerrarse la conexión del backend.
    """
    conn = engine.connect()
    try:
        acquired = bool(conn.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}).scalar())
        try:
            yield acquired
        finally:
            if acquired:
                conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
    finally:
        conn.close()

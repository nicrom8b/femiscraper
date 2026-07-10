# Design — add-ingest-command

## Estructura

```python
# femiscraper/ingest.py

INGEST_LOCK_KEY = 764_301_001  # constante arbitraria del proyecto, documentada

@dataclass
class StageResult:
    nombre: str
    ok: bool
    intentos: int
    duracion_s: float
    detalle: dict[str, int]   # counts específicos del stage

@dataclass
class IngestStats:
    stages: list[StageResult]
    ok: bool                   # True si los 3 stages terminaron OK
    skipped: bool              # True si el lock estaba ocupado
    duracion_total_s: float

class IngestPipeline:
    def __init__(self, stages, retries=1, backoff_base=30.0, sleep=time.sleep): ...
    def run(self) -> IngestStats: ...
```

## Decisiones

### 1. Stages como callables inyectados

`IngestPipeline` recibe una lista de `(nombre, callable)` — no conoce scraping ni embeddings. El wiring real vive en `cmd_ingest` de `main.py`:

- **scrape**: `ScraperRunner(_build_scrapers(...), SessionLocal).run()` → suma de `ScrapeStats.guardadas`.
- **classify**: `classify_pending(session, model_path, batch_size)` — función extraída de `cmd_classify` (el subcomando existente pasa a delegarle).
- **embed**: `EmbeddingPipeline(...).run()` → `PipelineStats`.

Esto permite testear retry/aborto/resumen con callables fake (que fallan N veces, cuentan invocaciones) sin tocar DB ni modelos. Es el mismo patrón de inyección que `ScraperRunner(scrapers, session_factory)`.

### 2. Advisory lock session-level, no transaction-level

`pg_try_advisory_lock(key)` (session-level) en una conexión dedicada que vive lo que dura el pipeline:

- **No bloqueante**: si está tomado, devuelve `false` inmediatamente → skip limpio con exit 0. Un lock bloqueante encolaría ingestas (peor: la de las 13:00 esperando a una de las 06:00 colgada).
- **Session-level y no transaction-level** porque el pipeline abre y cierra múltiples transacciones (una por stage/batch); un lock transaccional se liberaría en el primer commit.
- **Liberación garantizada**: si el proceso muere, Postgres libera el lock al cerrarse la conexión. No hay estado sucio que limpiar (a diferencia de un lockfile).
- Key: constante `INGEST_LOCK_KEY` — cualquier valor bigint fijo; documentado en el módulo.
- Exit 0 (no error) en skip: para cron, una corrida solapada no es una falla operativa — es el sistema funcionando como fue diseñado.

### 3. Retry con backoff, sleep inyectable

`intento n` espera `backoff_base * 2^(n-1)` segundos antes de reintentar (30s, 60s, ...). `sleep` se inyecta (default `time.sleep`) para que los tests corran instantáneos verificando las duraciones pedidas.

Solo se reintenta ante `Exception` — no ante `KeyboardInterrupt`/`SystemExit`.

### 4. Aborto en cascada + idempotencia

Si un stage agota reintentos, los siguientes no corren y el exit code es 1. Es la política correcta porque cada stage consume el output del anterior, y los tres son idempotentes (dedup por URL / `WHERE clasificacion IS NULL` / `WHERE embedding IS NULL`): la próxima corrida se pone al día sola. No hay estado intermedio que reparar.

### 5. Resumen con formato estable

```
INGEST RESUMEN
  scrape:   ok  intentos=1  42 guardadas, 118 duplicadas  (312.4s)
  classify: ok  intentos=1  42 clasificadas               (8.1s)
  embed:    ok  intentos=2  40 embebidas                  (95.0s)
  TOTAL:    ok  (415.5s)
```

La línea `TOTAL:` con `ok`/`FALLO` es el ancla para grep en logs de cron.

## Testing

- **Unit (stages fake)**: pipeline completo OK; stage 1 falla siempre → stages 2-3 no se invocan y exit stats reflejan fallo; stage falla 1 vez y retry lo rescata; backoff llama sleep con 30/60; resumen y stats correctos; lock ocupado → `skipped=True`, stages no invocados.
- **Integration (marker `integration`)**: dos sesiones Postgres reales — la primera toma `pg_try_advisory_lock`, la segunda obtiene `false`; al cerrar la primera conexión, la segunda obtiene `true`.
- **CLI**: `ingest --help` lista flags; exit codes 0/1 según resultado (pipeline mockeado).

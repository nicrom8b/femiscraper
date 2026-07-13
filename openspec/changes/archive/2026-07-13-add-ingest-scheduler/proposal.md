# Change: Scheduler de ingesta en docker-compose (2 corridas diarias)

## Why

Con el orquestador `ingest` implementado (`add-ingest-command`) falta el disparador automático. Los medios jujeños publican principalmente a la mañana y durante la jornada; se decidió correr la ingesta **dos veces por día: 06:00 y 13:00 hora de Jujuy** (mañana + mediodía). El scheduling debe vivir dentro de docker-compose — no en el crontab del host — para mantener todo el stack declarado en un solo lugar (dev/prod parity, principio del proyecto) y que el deploy a un VPS sea `docker compose up`.

Se descartó exponer un endpoint HTTP (`POST /scrape`) disparado por curl: reimplementa a mano lo que cron+proceso efímero ya resuelve (scheduling, lock, exit codes) y agrega superficie de ataque sin un consumidor externo real hoy. Documentado como camino de extensión futura en el ADR.

## What Changes

- Nuevo servicio `ingest-job` en `docker-compose.yml`: build target `serve` (necesita ML para el stage embed), **sin bind mounts de dev** (un job de producción no quiere hot-reload), sin puertos, `profiles: ["jobs"]`, command `python -m femiscraper.main ingest`.
- Nuevo servicio `scheduler` en `docker-compose.yml`: imagen `docker:cli`, `crond` de BusyBox en foreground, socket de Docker montado, `TZ=America/Argentina/Jujuy`, `profiles: ["cron"]`, `restart: unless-stopped`. Monta el proyecto para poder invocar `docker compose run`.
- Nuevo `scripts/crontab` con dos entradas (`0 6 * * *` y `0 13 * * *`) que ejecutan `docker compose run --rm ingest-job`.
- Documentación: sección "Operación" en `README.md` (cómo activar el cron, cómo ver logs, cómo correr una ingesta manual) + nota en el ADR sobre el trade-off del socket mount.

## Capabilities

### Modified Capabilities

- `deployment`: agrega el contrato del scheduler (horarios, timezone, servicios `ingest-job` y `scheduler`, aislamiento del job).

## Impact

- **Modificado**: `docker-compose.yml`, `Dockerfile`, `README.md`, `ARCHITECTURE.md`, `docs/adr/0001-monolito-modular.md`
- **Nuevo**: `scripts/crontab`
- **Sin código Python nuevo** — este change es puramente de infraestructura declarativa
- **Sin migraciones Alembic**
- **Hallazgos de implementación no anticipados en el diseño original** (los tres forzaron tocar `Dockerfile`, no solo `docker-compose.yml`):
  1. La imagen `serve` nunca copiaba `models/` — el stage `classify` de `ingest` habría fallado dentro de `ingest-job` (sin bind mounts) por no encontrar `models/classifier.joblib`. Se agregó `COPY models ./models` al target `serve`.
  2. `docker:cli` no incluye `tzdata` — `TZ=America/Argentina/Jujuy` no tenía efecto. Se agregó un target `scheduler` (`FROM docker:cli` + `apk add tzdata`) y el compose buildea ese target.
  3. BusyBox `crond` no soporta la asignación `PROJECT_DIR=` dentro del crontab ni hereda el `working_dir` del contenedor para los jobs — el crontab final inlinea el path absoluto y antepone `cd $PATH &&` en cada línea (ver design.md §1 y §3).
- **Depende de**: `split-docker-images` (target `serve`) y `add-ingest-command` (subcomando `ingest`)
- **Seguridad**: montar el socket de Docker le da al contenedor scheduler control total del daemon (equivalente a root en el host). Aceptable en el VPS single-tenant del proyecto; documentado explícitamente en el ADR. El scheduler corre bajo profile `cron` — en dev no se levanta salvo pedido explícito.
- **Solapamiento**: no requiere protección en el crontab — el advisory lock de `ingest` (change anterior) ya garantiza una sola ingesta a la vez.

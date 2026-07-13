# Tasks — add-ingest-scheduler

> Prerrequisitos: `split-docker-images` (target `serve`) y `add-ingest-command` (subcomando `ingest`) implementados.

## 1. Servicio ingest-job

- [x] 1.1 Agregar servicio `ingest-job` a `docker-compose.yml`: target `serve`, env_file, DB_URL a postgres del compose, `depends_on: postgres healthy`, `profiles: ["jobs"]`, SIN bind mounts de código, SIN puertos, command `python -m femiscraper.main ingest`
- [x] 1.2 `docker compose run --rm ingest-job` manual — el pipeline corre completo y el resumen `TOTAL:` aparece en la salida — **validado: `INGEST RESUMEN ... TOTAL: ok (50.2s)`**
- [x] 1.3 Verificar aislamiento: `docker compose run --rm ingest-job ls /app/femiscraper` muestra el código de la imagen (no el working tree — editar un archivo local y confirmar que el job no lo ve) — **validado: se modificó `femiscraper/__init__.py` en el host y el contenedor siguió viendo el archivo vacío de la imagen**

## 2. Crontab

- [x] 2.1 Crear `scripts/crontab` con la asignación `PROJECT_DIR=` (path absoluto del proyecto, mismo valor que expande `${PWD}` en el compose) y las 2 entradas (06:00 y 13:00) con redirección a `/proc/1/fd/1` (ver design.md §3). Validar que BusyBox crond soporta la asignación; si no, inlinear el path en las dos líneas — **validado: no soporta la asignación (probado con `docker run docker:cli` + `crond -f`, la variable llega vacía); se inlineó el path en ambas líneas**
- [x] 2.2 Verificar permisos compatibles con BusyBox crond (owner/permisos del archivo montado) — **validado: mount `:ro` con 644 root:root, crond arranca sin warnings de permisos**

## 3. Servicio scheduler

- [x] 3.1 Agregar servicio `scheduler` a `docker-compose.yml`: imagen `docker:cli`, `TZ=America/Argentina/Jujuy`, socket mount, proyecto montado en el mismo path del host, crontab montado en `/etc/crontabs/root:ro`, `working_dir`, `profiles: ["cron"]`, `restart: unless-stopped`, command `crond -f -l 2` — **gap encontrado: `docker:cli` no trae `tzdata`, así que `TZ=` no tenía efecto; se agregó un target `scheduler` al Dockerfile (`FROM docker:cli` + `apk add tzdata`) y el compose ahora buildea ese target en vez de usar la imagen pelada**
- [x] 3.2 `docker compose --profile cron up -d scheduler` — levanta sin errores — **validado, y se confirmó que `docker compose up -d` (sin profile) NO lo levanta**
- [x] 3.3 Verificar TZ: `docker compose exec scheduler date` muestra hora de Jujuy — **validado tras el fix: `Fri Jul 10 22:59:36 -03 2026`**

## 4. Verificación end-to-end con schedule de prueba

- [x] 4.1 Cambiar temporalmente el crontab a `* * * * *` y reiniciar el scheduler — **gap encontrado en el primer intento: crond no hereda el `working_dir` del contenedor para los jobs (se probó sin el `cd $PROJECT_DIR &&` y falló con "no configuration file provided"); con el `cd` explícito (como en el crontab definitivo) funcionó**
- [x] 4.2 Esperar 2 minutos — `docker compose logs scheduler` muestra 2 corridas del job con resumen `TOTAL:` de ingest — **validado: 2 corridas consecutivas con `TOTAL: ok (49.5s)` cada una**
- [x] 4.3 Lanzar una ingesta manual larga y verificar que la corrida del cron hace skip por advisory lock (exit 0, log "ingesta en curso") — **validado: lock tomado manualmente vía `pg_advisory_lock` desde psql, `docker compose run --rm ingest-job` logueó "Ingesta en curso detectada (lock ocupado) — skip." y salió con exit 0**
- [x] 4.4 Restaurar el crontab definitivo (06:00 / 13:00) y reiniciar el scheduler — **hecho, verificado con `docker compose exec scheduler cat /etc/crontabs/root`**

## 5. Documentación

- [x] 5.1 `README.md` — sección "Operación": activar el scheduler (`docker compose --profile cron up -d`), ver logs, correr ingesta manual (`docker compose run --rm ingest-job`), ajustar horarios
- [x] 5.2 `docs/adr/0001-monolito-modular.md` — agregar nota del trade-off del socket mount y por qué crond-en-compose vs Ofelia vs cron del host
- [x] 5.3 `ARCHITECTURE.md` — diagrama/sección del flujo de ingesta programada (scheduler → ingest-job → stages → DB)

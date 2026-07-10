# Tasks — add-ingest-scheduler

> Prerrequisitos: `split-docker-images` (target `serve`) y `add-ingest-command` (subcomando `ingest`) implementados.

## 1. Servicio ingest-job

- [ ] 1.1 Agregar servicio `ingest-job` a `docker-compose.yml`: target `serve`, env_file, DB_URL a postgres del compose, `depends_on: postgres healthy`, `profiles: ["jobs"]`, SIN bind mounts de código, SIN puertos, command `python -m femiscraper.main ingest`
- [ ] 1.2 `docker compose run --rm ingest-job` manual — el pipeline corre completo y el resumen `TOTAL:` aparece en la salida
- [ ] 1.3 Verificar aislamiento: `docker compose run --rm ingest-job ls /app/femiscraper` muestra el código de la imagen (no el working tree — editar un archivo local y confirmar que el job no lo ve)

## 2. Crontab

- [ ] 2.1 Crear `scripts/crontab` con la asignación `PROJECT_DIR=` (path absoluto del proyecto, mismo valor que expande `${PWD}` en el compose) y las 2 entradas (06:00 y 13:00) con redirección a `/proc/1/fd/1` (ver design.md §3). Validar que BusyBox crond soporta la asignación; si no, inlinear el path en las dos líneas
- [ ] 2.2 Verificar permisos compatibles con BusyBox crond (owner/permisos del archivo montado)

## 3. Servicio scheduler

- [ ] 3.1 Agregar servicio `scheduler` a `docker-compose.yml`: imagen `docker:cli`, `TZ=America/Argentina/Jujuy`, socket mount, proyecto montado en el mismo path del host, crontab montado en `/etc/crontabs/root:ro`, `working_dir`, `profiles: ["cron"]`, `restart: unless-stopped`, command `crond -f -l 2`
- [ ] 3.2 `docker compose --profile cron up -d scheduler` — levanta sin errores
- [ ] 3.3 Verificar TZ: `docker compose exec scheduler date` muestra hora de Jujuy

## 4. Verificación end-to-end con schedule de prueba

- [ ] 4.1 Cambiar temporalmente el crontab a `* * * * *` y reiniciar el scheduler
- [ ] 4.2 Esperar 2 minutos — `docker compose logs scheduler` muestra 2 corridas del job con resumen `TOTAL:` de ingest
- [ ] 4.3 Lanzar una ingesta manual larga y verificar que la corrida del cron hace skip por advisory lock (exit 0, log "ingesta en curso")
- [ ] 4.4 Restaurar el crontab definitivo (06:00 / 13:00) y reiniciar el scheduler

## 5. Documentación

- [ ] 5.1 `README.md` — sección "Operación": activar el scheduler (`docker compose --profile cron up -d`), ver logs, correr ingesta manual (`docker compose run --rm ingest-job`), ajustar horarios
- [ ] 5.2 `docs/adr/0001-monolito-modular.md` — agregar nota del trade-off del socket mount y por qué crond-en-compose vs Ofelia vs cron del host
- [ ] 5.3 `ARCHITECTURE.md` — diagrama/sección del flujo de ingesta programada (scheduler → ingest-job → stages → DB)

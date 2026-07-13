# Design — add-ingest-scheduler

## Decisiones

### 1. Scheduler = contenedor `docker:cli` + crond, no Ofelia ni cron del host

| Opción | Veredicto |
|---|---|
| **`docker:cli` + crond invocando `docker compose run`** (elegida) | Los jobs reutilizan la definición de servicios del compose (env_file, red, imagen) — cero duplicación de config, una sola fuente de verdad. |
| Ofelia (scheduler docker-native por labels) | Los jobs se definen en labels (`ofelia.job-run.x.image/.environment/...`) → duplica DB_URL, red y demás config que el compose ya declara. Dos fuentes de verdad. |
| Cron del host | Rompe dev/prod parity: el stack deja de ser autocontenido en compose; el deploy requiere tocar el crontab del VPS a mano. |

La imagen `docker:cli` incluye BusyBox `crond` y el plugin de compose. **Actualizado tras implementación:** `docker:cli` no incluye el paquete `tzdata` (Alpine no lo trae por default) — sin él, `TZ=America/Argentina/Jujuy` no tiene ningún efecto y `crond` corre en UTC. Se agregó un target `scheduler` al `Dockerfile` (`FROM docker:cli AS scheduler` + `RUN apk add --no-cache tzdata`) y el compose buildea ese target en vez de referenciar `docker:cli` directo — ver sketch actualizado en §5.

### 2. Pitfall crítico: paths de bind mounts en compose-run-desde-contenedor

Cuando el scheduler ejecuta `docker compose run`, quien crea el contenedor del job es el **daemon del host** — los paths de bind mounts se resuelven contra el filesystem del host, no contra el del scheduler. Dos mitigaciones combinadas:

1. El proyecto se monta en el scheduler **en el mismo path absoluto que en el host** (`${PWD}:${PWD}` + `working_dir: ${PWD}`), así los paths relativos del compose resuelven igual desde adentro. Beneficio adicional: el nombre de proyecto de compose deriva del nombre del directorio — al coincidir el path, el `compose run` desde el scheduler se adhiere a la red y al Postgres del proyecto ya levantado, en vez de crear un stack paralelo.
2. `ingest-job` se define **sin bind mounts de dev** (los `./femiscraper:/app/femiscraper` de hot-reload que tiene `app`). Correcto además conceptualmente: un job de producción corre el código de la imagen, no el del working tree.

### 3. Crontab en `scripts/crontab`, montado en el scheduler

```cron
# Ingesta femiscraper — hora de Jujuy (TZ del servicio scheduler)
# PROJECT_DIR = path absoluto del proyecto EN EL HOST — debe coincidir con el
# mount ${PWD} del servicio scheduler (ver §2). Editarlo al deployar; la task 2.1 lo valida.
PROJECT_DIR=/ruta/absoluta/del/proyecto
0 6  * * * cd $PROJECT_DIR && docker compose run --rm ingest-job >> /proc/1/fd/1 2>&1
0 13 * * * cd $PROJECT_DIR && docker compose run --rm ingest-job >> /proc/1/fd/1 2>&1
```

- `PROJECT_DIR` es una asignación dentro del propio crontab (un archivo estático no puede expandir variables del host): un solo lugar para editar en cada máquina, y es el **mismo valor** que `${PWD}` expande en el compose al levantar el scheduler. Si BusyBox crond no soportara la asignación, el fallback es inlinear el path en las dos líneas — la task 2.1 valida cuál aplica.
- Redirección a `/proc/1/fd/1`: el output del job aparece en `docker compose logs scheduler` (stdout del proceso crond), sin archivos de log custom que rotar.
- Los horarios exactos son valores editables; si los resúmenes de ingest muestran que los medios publican a otra hora, se ajusta el crontab sin tocar código.
- Sin flock ni chaining: el advisory lock de `ingest` ya cubre el solapamiento.
- **Actualizado tras implementación:** BusyBox `crond` tampoco hereda el `working_dir` del contenedor para los jobs que dispara (se probó una entrada sin `cd` y falló con "no configuration file provided: not found"). El `cd $PROJECT_DIR &&` explícito en cada línea no es solo defensivo — es obligatorio.

### 4. Timezone

`TZ=America/Argentina/Jujuy` en el servicio scheduler. Sin esto, crond corre en UTC y "las 6" serían las 3 AM en Jujuy. Los stages y la DB no cambian (timestamps siguen siendo UTC/aware); solo la interpretación del crontab es local.

### 5. Sketch del compose (actualizado post-implementación)

```yaml
ingest-job:
  build: {context: ., target: serve}
  env_file: .env
  environment:
    DB_URL: postgresql+psycopg://femiscraper:femiscraper@postgres:5432/femiscraper
    EMBEDDING_MODEL: ${EMBEDDING_MODEL:-intfloat/multilingual-e5-base}
  depends_on:
    postgres: {condition: service_healthy}
  volumes:
    - hf_cache:/root/.cache/huggingface   # evita re-descargar el modelo en cada corrida
  profiles: ["jobs"]
  command: ["--no-sync", "python", "-m", "femiscraper.main", "ingest"]

scheduler:
  build: {context: ., target: scheduler}   # docker:cli + tzdata — ver §1
  restart: unless-stopped
  environment:
    TZ: America/Argentina/Jujuy
  volumes:
    - /var/run/docker.sock:/var/run/docker.sock
    - .:${PWD}          # mismo path que el host (ver §2)
    - ./scripts/crontab:/etc/crontabs/root:ro
  working_dir: ${PWD}
  profiles: ["cron"]
  command: ["crond", "-f", "-l", "2"]
```

- `EMBEDDING_MODEL` y el volumen `hf_cache` reutilizan el mismo patrón que `femiscraper-mcp`, para que el stage `embed` de `ingest` no vuelva a descargar el modelo en cada corrida programada.
- `--no-sync` evita que el `ENTRYPOINT ["uv", "run"]` reinstale dependencias (incluidas las de dev, como `ruff`) en cada invocación — mismo flag que ya usa `femiscraper-mcp`.
- (BusyBox crond lee `/etc/crontabs/root`; el soporte de la asignación `PROJECT_DIR=` en el crontab y los permisos del archivo montado se validaron en la task 2 — **no soportada, se inlineó el path**, ver §3.)

## Verificación

Sin esperar a las 06:00: se valida con un crontab temporal `* * * * *` (cada minuto), confirmando que el job corre, que su output aparece en `docker compose logs scheduler`, y que el resumen `TOTAL:` de ingest está presente. Después se deja el crontab definitivo.

## Riesgos

- **Socket de Docker montado** = control total del daemon desde el scheduler (root-equivalente en el host). Trade-off aceptado para el VPS single-tenant; documentado en ADR. Mitigación parcial: el scheduler solo corre bajo profile `cron`.
- **BusyBox crond y permisos del crontab**: exige owner root y permisos restrictivos; el mount `:ro` desde el repo puede requerir ajuste de permisos — cubierto en la verificación con schedule de prueba.
- **Hallazgo post-implementación — sleep/wake del host descarta ticks de crond:** en la verificación en vivo (dejar el scheduler corriendo varios días en una laptop macOS) se confirmaron las corridas de las 06:00 y 13:00 del primer día, pero se perdieron 3 corridas subsiguientes sin ningún error en los logs — `crond` (pid 1) nunca crasheó. Causa: cada sleep del host (144 ciclos de sleep/wake registrados por `pmset -g log` en ~3 días) pausa la VM de Docker Desktop completa; BusyBox crond no hace catch-up de los ticks perdidos durante ese lapso, simplemente los descarta. **No aplica en el VPS de producción** (siempre despierto, sin suspensión) — es una limitación exclusiva de correr esto en una laptop de desarrollo. Mitigación para pruebas locales: reiniciar el `scheduler` (`docker compose --profile cron restart scheduler`) después de que la máquina haya dormido, para que `crond` retome con una referencia de reloj fresca.

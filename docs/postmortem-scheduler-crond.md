# Postmortem — la ingesta programada nunca corrió (2026-08-08 → 2026-09-06)

**Detectado:** 2026-09-06, auditando el estado del sistema para el informe de grado de avance.
**Impacto:** 29 días sin ingesta automática. El corpus quedó congelado en la última
corrida manual. Sin pérdida de datos: el scraping es idempotente y recupera el atraso.
**Estado:** corregido y verificado en producción.

La auditoría destapó **cuatro** defectos encadenados: el cron que nunca disparaba (§3),
las imágenes anteriores a la capa 2 (§6), los contenedores apuntando a `localhost` (§7) y
la imagen sin el prompt de la capa 2 (§8). Los cuatro tenían que estar bien para que la
ingesta automática funcionara, y ninguno lo estaba.

**El patrón es el mismo en los cuatro: el camino manual funcionaba y el automatizado no,
y sólo se ejercitaba el manual.** La capa 2 se corrió con el `.venv` del host, la base se
consultó con `psql` desde el host, el ingest se lanzó a mano. Todo pasaba por el host, que
es justo donde `localhost` es correcto, donde `data/` está en su lugar y donde no
interviene `crond`. El cron tapaba a los otros tres: como nunca disparaba, nadie llegó a
ver lo que fallaba después.

---

## 1. Síntoma

El servicio `scheduler` figuraba `Up 4 weeks` y sano. Pero:

- `max(fecha_scraping)` en producción era **2026-08-12**, tres semanas atrás.
- `docker logs femiscraper-scheduler-1` devolvía **cero líneas** en cuatro semanas.
- El journal de `dockerd` del host no registraba **ningún** contenedor `ingest-job`
  creado desde el 2026-08-10.

Los dos ingests que sí habían ocurrido (2026-08-06, 1.505 noticias; 2026-08-12, 161)
fueron manuales. La conclusión de que "el scheduler funciona" se apoyaba en que el
contenedor estaba levantado, que es exactamente lo que este fallo deja intacto.

## 2. Descarte

Todo lo que parecía sospechoso estaba bien:

| Hipótesis | Verificación | Resultado |
|---|---|---|
| El crontab no está montado | `ls -la /etc/crontabs/root` adentro | Presente |
| `crond` no está corriendo | `ps aux` → PID 1 = `crond -f -l 2` | Corriendo |
| Terminadores CRLF | `od -c` del archivo | LF, con newline final |
| Falta el symlink de BusyBox | `/var/spool/cron/crontabs -> /etc/crontabs` | Existe |
| Timezone mal resuelta | `date` adentro, `TZ` seteada, `tzdata` instalado | Correcta |
| Sin acceso al socket de Docker | `docker ps` desde el scheduler | Funciona |
| El job en sí está roto | `docker compose run --rm ingest-job` a mano | Funciona |
| El redirect a `/proc/1/fd/1` no llega | `echo` de prueba a ese fd | Aparece en `docker logs` |

## 3. Causa raíz

**BusyBox `crond` descarta en silencio los crontabs de `/etc/crontabs/` cuyo dueño no
coincide con el usuario que nombra el archivo.** El archivo se llama `root`, o sea uid 0,
pero llegaba por bind-mount desde el host con el uid de `nicro` (1000). `crond` levantaba,
despertaba cada 60 segundos y nunca cargaba una sola entrada.

Aislado experimentalmente en el server, con la misma imagen y una única variable:

| Crontab montado | Dueño | Modo | ¿Ejecuta un job `* * * * *`? |
|---|---|---|---|
| Bind-mount del host (**= producción**) | uid 1000 | 664 | **No** — 0 ejecuciones en 12 min |
| Bind-mount de archivo creado por root | root | 600 | Sí, cada minuto |
| Bind-mount de archivo creado por root | root | 664 | Sí, cada minuto |
| Escrito adentro del contenedor | root | 600 | Sí, cada minuto |

No es el bind-mount, no son los permisos, no es el contenido: es **el dueño**. Con
`crond -f -d 0` (máxima verbosidad) el caso que falla no emite ni una línea de parseo —
ni siquiera un "ignoring file". El caso que funciona emite `crond: file root:`,
`crond: line ...`, `crond: job: ...` y después ejecuta.

## 4. Por qué tardó un mes en detectarse

El fallo fue invisible por partida doble, y esta es la parte que más importa:

1. **`crond` no reporta el descarte.** Ni a nivel de log 0.
2. **El servicio corría con `-l 2`, que loguea a syslog.** En el contenedor no hay
   demonio de syslog, así que todo se perdía. Un `docker logs` vacío parecía "sin
   novedad" cuando en realidad era "sin ningún log posible".

El healthcheck tampoco ayudaba: el proceso estaba vivo y respondía. Un scheduler que no
dispara nada es indistinguible de uno ocioso si no se mira lo que produce.

### Y por qué la validación de julio no lo detectó

El change `add-ingest-scheduler` se cerró el 2026-07-13 con 15/15 tareas y **dos corridas
consecutivas disparadas por crond con `TOTAL: ok`**. Esas corridas fueron reales, pero se
validaron en la laptop de desarrollo, no en el server.

La explicación probable —**no verificada**, porque el entorno de dev no estaba disponible
para confirmarla— es que Docker Desktop en macOS no preserva el uid del host en los bind
mounts y los presenta como root adentro del contenedor. Si es así, la condición que rompe
en Linux sencillamente no se daba en dev.

**Lección:** una validación end-to-end en dev no vale como validación de producción cuando
el mecanismo depende de la semántica del filesystem. El propio change ya había registrado
una brecha dev/prod parecida —el sleep/wake de macOS descarta ticks de crond— pero esa era
ruidosa y esta es silenciosa.

## 5. Corrección

En `docker-compose.yml`, servicio `scheduler`:

- El crontab se monta en un **path de staging** (`/etc/crontab.src`), no directamente
  sobre `/etc/crontabs/root`.
- El `command` lo **copia y le hace `chown root:root`** antes de `exec crond`. El archivo
  del repo sigue siendo de `nicro` y editable con git; el que lee `crond` es de root.
- `crond` pasa de **`-l 2` a `-d 2`**: mismo nivel de log, pero a stderr, o sea visible
  en `docker logs`.

Costo: editar `scripts/crontab` ahora requiere `docker compose restart scheduler`.

Guard de regresión: `tests/test_scheduler_config.py` — falla si alguien vuelve a montar
el crontab directo sobre `/etc/crontabs/root`, si el arranque deja de reasignarlo a root,
o si `crond` vuelve a loguear a syslog.

## 6. Defecto asociado, encontrado en la misma auditoría

Las imágenes desplegadas eran **anteriores a la capa 2**. `femiscraper-ingest-job` se
construyó el 2026-08-12 y el stage `extraer` se sumó el 2026-08-30. Verificado sobre la
imagen que estaba en el server:

```
subcomandos en la imagen: classify embed ingest mcp-serve sample scrape search stats train
subcomandos en el código: classify embed extraer ingest mcp-serve sample scrape search stats train
                                    ^^^^^^^ falta
```

O sea que arreglar sólo el cron habría dejado corriendo una ingesta de tres stages
(`scrape → classify → embed`) sin clasificación de `tipo_caso`, sin extracción UFEM y
sin el segundo filtro que rechaza el ~39% de falsos positivos de la capa 1. La corrida
de producción de la capa 2 del 2026-08-30 se había hecho con el `.venv` del host, no
con la imagen.

**Lección operativa:** el pipeline se ejecutó a mano lo suficiente como para que nadie
notara que el camino automatizado había quedado atrás. Después de tocar el CLI o las
migraciones hay que rebuildear las imágenes, no sólo correr el comando en el host.

## 7. Segundo defecto latente: los contenedores apuntaban a `localhost`

Al correr la primera ingesta real con el cron ya arreglado, falló al instante:

```
sqlalchemy.exc.OperationalError: connection to server at "127.0.0.1", port 5432 failed:
Connection refused
```

`DB_URL` en `.env` es la URL **del host** (`@localhost:5432`), correcta porque Postgres
publica el puerto en `127.0.0.1`. Adentro de un contenedor, `localhost` es el propio
contenedor.

El commit `65df715` (2026-08-30, *parametrizar credenciales Postgres en .env*) reemplazó

```yaml
DB_URL: postgresql+psycopg://femiscraper:femiscraper@postgres:5432/femiscraper
```

por `DB_URL: ${DB_URL}`. La password dejó de estar hardcodeada, que era el objetivo, pero
los contenedores pasaron a apuntar al host equivocado.

**Por qué no se notó:** el contenedor `femiscraper-mcp` se había creado **antes** de ese
commit y conservaba el valor viejo y correcto en su entorno. Seguía funcionando. El
defecto sólo se manifiesta al crear un contenedor nuevo — o sea, en cada `ingest-job`, y
en el próximo `docker compose up -d femiscraper-mcp`, que habría cortado el acceso del
chatbot al corpus sin que nadie tocara el código del MCP.

**Corrección:** el compose vuelve a fijar el host `postgres` en `app`, `femiscraper-mcp` e
`ingest-job`, tomando la password de `.env`:

```yaml
DB_URL: postgresql+psycopg://femiscraper:${POSTGRES_PASSWORD}@postgres:5432/femiscraper
```

El host es topología de la red de Docker, no un secreto: fijarlo no reintroduce lo que
`65df715` vino a resolver. Guard de regresión en `tests/test_compose_db_url.py`, que
además verifica que la password se siga leyendo de `.env`.

**Lección:** una variable con el mismo nombre no significa lo mismo dentro y fuera de la
red de Docker. Y un contenedor de larga vida puede enmascarar durante semanas una
regresión de configuración, porque conserva el entorno con el que fue creado.

## 8. Tercer defecto latente: la imagen no lleva el prompt de la capa 2

Con el cron arreglado y la URL de la base corregida, la ingesta corrió de verdad y avanzó
hasta el último paso:

```
INGEST RESUMEN
  scrape:   ok     463 guardadas, 0 duplicadas, 0 invalidas   (423.7s)
  classify: ok     340 irrelevante, 123 relevante               (2.9s)
  embed:    ok     123 embebidas, 0 fallidas                   (79.6s)
  extraer:  FALLO  intentos=2                                  (30.0s)
```

```
FileNotFoundError: Prompt UFEM no encontrado: /app/data/prompt_ufem.md
```

`femiscraper/llm/prompt.py` lee el prompt de `data/prompt_ufem.md`, **un path relativo a
la raíz del repo**, no un recurso del paquete. El stage `serve` del Dockerfile copiaba
`femiscraper/`, `alembic/` y `models/`, pero nunca `data/`. `.dockerignore` no lo excluye:
sencillamente faltaba el `COPY`.

**Por qué no se notó:** la capa 2 se corrió siempre desde el `.venv` del host, donde
`data/` está en su lugar. La corrida de producción del 2026-08-30 (619 noticias, 2 h 49
min) nunca ejercitó la imagen.

**Corrección:** `COPY data/prompt_ufem.md ./data/prompt_ufem.md` en el stage `serve`. Se
copia el archivo suelto y no `data/` entero para no sumar `data/snapshots` (3 MB) a la
imagen. Guard de regresión en `tests/test_dockerfile_assets.py`, que verifica que el asset
exista en el repo, que el stage lo copie y que `.dockerignore` no lo excluya.

## 9. Continuación

El 2026-09-08 la ingesta ya arreglada destapó un incidente distinto en el mismo stage
`extraer`, con el mismo patrón de fondo: ver
[postmortem de la capa 2](postmortem-capa2-opencode-go.md).

## 10. Qué mirar para saber que sigue funcionando

```bash
# 1. crond cargó el crontab (esta línea sólo aparece si lo parseó de verdad)
docker logs femiscraper-scheduler-1 2>&1 | grep "file root:"

# 2. hubo ingestas recientes
docker logs --since 48h femiscraper-scheduler-1 2>&1 | grep -E "ingest|scrape"

# 3. el corpus se sigue moviendo — tiene que dar hoy o ayer
psql -c "select max(fecha_scraping)::date from noticias"
```

Si (3) se atrasa más de dos días, el scheduler dejó de disparar.

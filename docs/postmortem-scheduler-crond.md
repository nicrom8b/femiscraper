# Postmortem — la ingesta programada nunca corrió (2026-08-08 → 2026-09-06)

**Detectado:** 2026-09-06, auditando el estado del sistema para el informe de grado de avance.
**Impacto:** 29 días sin ingesta automática. El corpus quedó congelado en la última
corrida manual. Sin pérdida de datos: el scraping es idempotente y recupera el atraso.
**Estado:** corregido y verificado en producción.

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

## 7. Qué mirar para saber que sigue funcionando

```bash
# 1. crond cargó el crontab (esta línea sólo aparece si lo parseó de verdad)
docker logs femiscraper-scheduler-1 2>&1 | grep "file root:"

# 2. hubo ingestas recientes
docker logs --since 48h femiscraper-scheduler-1 2>&1 | grep -E "ingest|scrape"

# 3. el corpus se sigue moviendo — tiene que dar hoy o ayer
psql -c "select max(fecha_scraping)::date from noticias"
```

Si (3) se atrasa más de dos días, el scheduler dejó de disparar.

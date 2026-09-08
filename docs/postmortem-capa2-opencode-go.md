# Postmortem — la capa 2 caída por un cambio del proveedor (2026-09-07 → 2026-09-08)

**Detectado:** 2026-09-08, en una revisión de rutina del estado del sistema.
**Impacto:** ~36 horas sin clasificación de segunda capa. 28 noticias relevantes quedaron
sin `tipo_caso` ni campos UFEM, acumulándose a razón de unas 8 por día. Sin pérdida de
datos: la cola es idempotente y se drenó completa.
**Estado:** corregido y verificado en producción.

Es el segundo incidente del mismo tipo que el del scheduler
([postmortem](postmortem-scheduler-crond.md)), y conviene leerlos juntos.

---

## 1. Qué pasó

El 2026-09-06 se arregló la ingesta programada y quedó corriendo sola. Funcionó: cinco
corridas puntuales, 06:00 y 13:00 hora de Jujuy, con el corpus creciendo unas 45 noticias
por día. Pero desde la corrida del 2026-09-07 el último stage empezó a fallar en el 100 %
de las noticias, y el resumen del ingest **seguía diciendo `TOTAL: ok`**.

```
extraer: ok  0 total, 0 no_aplica, 0 abstenciones,  4 errores_llm, 0 con_ufem
extraer: ok  0 total, 0 no_aplica, 0 abstenciones,  8 errores_llm, 0 con_ufem
extraer: ok  0 total, 0 no_aplica, 0 abstenciones, 17 errores_llm, 0 con_ufem
extraer: ok  0 total, 0 no_aplica, 0 abstenciones, 22 errores_llm, 0 con_ufem
```

El contador de errores crecía con la cola. Nada procesado, nunca.

## 2. Causa raíz

**OpenCode Go cambió su contrato de API el 2026-09-07** y empezó a exigir un header de
sesión. Sin él responde HTTP 400:

```
Error from provider (Console Go): Request is missing x-opencode-session
and cannot be routed efficiently.
```

El chatbot Siempre Vivas **ya lo había absorbido ese mismo día** — su `my_agent/agent.py`
manda `x-opencode-session` y un `User-Agent` propio, con el comentario que fecha el
cambio. femiscraper comparte el proveedor y el modelo con el chatbot por decisión de
arquitectura (ADR-001 del vault), pero no comparte el código del cliente, así que el
cambio se absorbió en un repo y no en el otro.

**Corrección:** se espeja el patrón del chatbot en `ExtractorLLM._pedir`, con el session
regenerado por request. Un session fijo hace que el proveedor cachee el prompt.

## 3. Los dos defectos que lo mantuvieron invisible 36 horas

### 3.1 `tenacity` faltaba en la imagen, y eso ocultaba el error real

El mensaje que aparecía en los logs no era el del proveedor sino:

```
Fallo la llamada al LLM: tenacity import failed please run `pip install tenacity`.
Error No module named 'tenacity'
```

LiteLLM importa `tenacity` **sólo cuando tiene que reintentar** (`num_retries=2`). Como
faltaba, el reintento explotaba y su excepción reemplazaba a la del proveedor. El
diagnóstico real apareció recién al correr una extracción con `LLM_NUM_RETRIES=0`.

Por qué faltaba: `tenacity` estaba en el `.venv` del host, arrastrado por una dependencia
de desarrollo, y ausente en la imagen, que instala con `--no-dev`. LiteLLM no lo declara
como dependencia dura. **Es exactamente el mismo patrón dev/prod del postmortem del
scheduler:** el camino manual tenía la pieza y el automatizado no.

Esto también explica por qué la corrida manual del 2026-09-06 procesó 123 noticias sin un
solo error: ninguna llamada falló, así que el reintento nunca se usó y la ausencia de
`tenacity` no se notó.

**Corrección:** `tenacity` declarado en el extra `llm` de `pyproject.toml`.

### 3.2 El stage reportaba `ok` con la capa 2 completamente caída

`_ingest_stage_extraer` contaba los errores y devolvía normalmente, así que el resumen
decía `TOTAL: ok`. Un fallo del 100 % era indistinguible de una corrida sin cola.

**Corrección:** el stage falla si había cola y no se procesó ninguna noticia. Eso es una
falla sistémica —proveedor, credencial, contrato— y tiene que verse. Los errores
parciales, que son de datos, siguen sin tumbar la ingesta.

## 4. Daño colateral: el disco se llenó y Postgres se cayó

Al desplegar la corrección, Postgres entró en bucle de reinicio:

```
PANIC: could not write to file "pg_logical/replorigin_checkpoint.tmp": No space left on device
```

El disco estaba al **100 %, con 0 bytes libres**. Los rebuilds sucesivos de la imagen
`serve` —5,4 GB cada una, más su caché de build— consumieron el margen que quedaba: el
servidor ya venía al 89 % antes de esta serie de arreglos.

Se liberaron 20 GB podando caché de build e imágenes huérfanas, sin tocar volúmenes.
Postgres se recuperó solo y sin pérdida: los datos quedaron íntegros y consistentes.

**Riesgo abierto:** el servidor aloja además Jellyfin, WordPress, n8n y Ollama. La
capacidad libre es una variable operativa del proyecto y hoy no la mira nadie. Conviene
un chequeo de disco antes de cada rebuild, y podar la caché de build después.

## 5. Qué mirar

```bash
# 1. la capa 2 esta procesando, no solo "ok"
docker logs --since 24h femiscraper-scheduler-1 2>&1 | grep "extraer:"
#    -> "0 total" con "errores_llm" > 0 significa CAIDA, aunque diga ok

# 2. la cola no crece sola
psql -c "select count(*) from noticias where clasificacion='relevante' and tipo_caso is null"

# 3. hay disco
df -h /        # por debajo del 85% antes de cualquier rebuild
```

## 6. La lección, que es la misma de siempre

Tres incidentes seguidos, un solo patrón: **el camino automatizado tenía una condición que
el camino manual no ejercitaba.** El crontab con dueño distinto, la imagen sin el prompt,
la imagen sin `tenacity`. Y en los tres casos la falla se reportó como éxito o como
silencio.

Lo que cambió después de esta serie: cada uno de esos supuestos tiene ahora un test que
falla si se rompe, y los modos de falla que antes se reportaban `ok` ahora se reportan
`FALLO`.

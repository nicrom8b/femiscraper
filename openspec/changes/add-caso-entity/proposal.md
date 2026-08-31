# Change: El caso como entidad — resolución de víctimas y conteo de femicidios

## Why

`femicidios_confirmados()` devuelve **184 noticias**, pero esas 184 notas corresponden a **~40 casos reales**. Un observatorio cuenta casos, no artículos: mientras el conteo salga de contar filas, cualquier número que se publique está inflado por la cobertura mediática. La decisión de dirección del 2026-08-30 (la cobertura judicial de un femicidio es `femicidio`) es correcta y **agrava el efecto a propósito**: el caso Tamara Fierro tiene 33 notas.

El proyecto ya venía pidiendo esto: el tool MCP se llama **`consultar_caso(id)` pero recibe un id de noticia**. La entidad que el sistema promete no existe.

Medido sobre el corpus (corrida completa 2026-08-30, 619 noticias):

| Problema | Evidencia |
|---|---|
| **Schema singular** | `ResultadoExtraccion.victima` es `str \| None`, así que el array `victimas` tiene **1 elemento en 185 de 185 notas**: el extractor concatena en vez de listar |
| **Multivíctima concatenada** | 13 notas. El triple femicidio de Florencio Varela aparece en 5 órdenes distintos, con un error de tipeo (*Morena Verri* por *Verdi*) y un nombre truncado (*Morena* solo) |
| **Variantes del nombre** | *Tamara Fierro* (28) y *Tamara Soledad Fierro* (5) · *Daniela Mamaní* y *Daniela Araceli Mamani* |
| **Sin identificar** | 15 notas `femicidio` y 21 `tentativa` con víctima "sin identificar": no resolubles por nombre |

## What Changes

- **Schema de extracción en plural.** `ResultadoExtraccion.victimas: list[VictimaExtraida]` reemplaza a `victima`/`victima_edad`, y el prompt instruye una entrada por víctima. Corrige la causa raíz: hoy un caso de tres víctimas se persiste como una sola con los nombres pegados.
- **Normalización de nombres.** Extensiones `unaccent` y `pg_trgm` (disponibles en el Postgres, no instaladas) + función de normalización determinística: minúsculas, sin acentos, espacios colapsados, partículas (`de`, `del`, `la`) tratadas de forma estable.
- **Resolución de casos.** Pasada que agrupa noticias por conjunto de víctimas y asigna `caso_id`. El matching combina, en orden de confianza decreciente: (1) igualdad normalizada, (2) subconjunto de tokens —resuelve *Tamara Fierro* ⊂ *Tamara Soledad Fierro*—, (3) similitud por trigramas sobre el apellido, que resuelve *Verri*/*Verdi*.
- **Override manual.** Tabla `casos_merge_manual` para unir o separar a mano lo que el algoritmo falle. La resolución automática nunca sobrescribe una decisión manual (mismo principio que las 73 doradas frente al LLM).
- **`femicidios_confirmados()` devuelve casos**, y `contar_casos()` reporta el par **(casos identificados, notas sin identificar)** por separado, sin mezclarlos en un total engañoso.
- **CLI `resolver-casos`** con `--dry-run` (muestra los grupos propuestos sin escribir), `--reset` y `--limit`.
- **`consultar_caso` del MCP pasa a recibir un `caso_id`** y devuelve el caso con sus víctimas y sus notas. La consulta por noticia queda en `consultar_noticia`.

## Capabilities

### New Capabilities

- `caso-resolution`: agrupamiento de noticias en casos por resolución de entidades sobre el nombre de la víctima, con override manual y conteo que separa lo identificado de lo no identificable.

### Modified Capabilities

- `storage`: columna `caso_id`, tabla `casos_merge_manual`, `femicidios_confirmados()` con semántica de casos, `contar_casos()`.
- `llm-extraction`: schema de víctimas en plural y prompt correspondiente.
- `cli`: subcomando `resolver-casos`.
- `mcp-server`: `consultar_caso` por `caso_id`; `consultar_noticia` para el acceso por noticia.

## Impact

- **Nuevo**: `femiscraper/casos/` (`normalizacion.py`, `resolucion.py`), `tests/casos/`, migración `0009_caso_id`, `docs/resolucion-casos.md`.
- **Modificado**: `femiscraper/llm/schemas.py` (plural), `data/prompt_ufem.md`, `femiscraper/llm/batch.py`, `femiscraper/storage/{models,repository}.py`, `femiscraper/mcp_server/server.py`, `femiscraper/main.py`, `ARCHITECTURE.md`, `CLAUDE.md`.
- **Migración Alembic**: `0009` — `caso_id` (nullable), tabla `casos_merge_manual`, extensiones `unaccent` y `pg_trgm`.
- **Alcance de datos**: 233 noticias con `tipo_caso IN (femicidio, tentativa)`. Las notas `contexto` y `no_aplica` no participan (no tienen víctima por invariante desde la `0008`).
- **Re-extracción**: el cambio de schema a plural obliga a **re-extraer las 13 notas multivíctima** con `extraer --force`. El resto no cambia.
- **Costo LLM**: 13 llamadas.

## Non-Goals

- **No toca la capa 1** (clasificador binario, umbral 0.45, filtro de indexación) ni el retrieval.
- **No consolida atributos a nivel caso** (fecha del hecho, `estado_judicial` canónico, departamento). Eso exige resolver conflictos entre notas del mismo caso y queda para un change posterior si el informe lo pide.
- **No resuelve las "sin identificar" por fecha y lugar.** Se reportan aparte; agruparlas por proximidad temporal es una heurística que necesita validación de la dirección antes de escribirse.
- **No es una interfaz de revisión.** El override manual es una tabla y un comando, no una UI.

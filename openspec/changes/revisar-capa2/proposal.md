## Why

La capa 2 tiene tres salidas (`ARCHITECTURE.md`, informe 4.5.3): **clasificación**, **rechazo** (`no_aplica`: la nota pasa a `irrelevante` y sale del índice) y **duda** (confianza < 0,6: `requiere_revision`, sigue indexada). Medido en producción el 2026-11-22:

| | Notas |
|---|---|
| Relevantes | 2.519 |
| Dudas (`requiere_revision`) | 246 (9,8 %), 7 de ellas sin `tipo_caso` |
| Rechazos (`no_aplica`) | 1.132 |
| Correcciones manuales (`llm_model IS NULL` con `tipo_caso`) | 74 (las 73 doradas y la 1076) |

Hoy corregir es SQL a mano en producción (CU-07). La única protección de lo manual es una convención implícita: `llm_model IS NULL`. No queda registro de qué había puesto el modelo antes de la corrección, quién corrigió ni por qué se revisó esa nota. Sin eso no se puede contar una corrección como error del modelo, ni seguir reportando la tasa de rechazos erróneos con un intervalo. La del informe es 2 de 30 (6,7 %, IC 95 % de 0,8 % a 22,1 %), sobre una muestra **aleatoria** con semilla fija.

Un rechazo erróneo es más caro que una duda: la nota deja de existir para el chatbot (caso María Cash, nota 1076, reincorporada a mano el 2026-11-22).

## What Changes

Fase 1, toda en este repositorio. La API HTTP para la pantalla de staff del chatbot queda para una fase 2, junto con el change `staff-revision-capa2` de `siempre-vivas/chatbot`.

### Datos (migración `0012`)

- `noticias.tipo_caso_origen` (`llm` | `manual`, NOT NULL, default `llm`). La migración marca `manual` a las notas con `llm_model IS NULL` y `tipo_caso` cargado, que son las 74 de hoy. Hace explícita la convención sin cambiar qué cuenta como manual.
- Tabla `revisiones_capa2`, una fila por revisión:
  - el valor anterior (`clasificacion`, `tipo_caso`, `fuera_de_jujuy`, `llm_model`, `score_tipo_caso`) y el valor nuevo;
  - la acción (`corregir`, `confirmar`);
  - el **origen de la revisión** (`muestra_aleatoria` con su semilla, `cola_priorizada` o `puntual`);
  - quién revisó, cuándo y una nota libre.

  Sirve para la matriz de confusión y para las tasas.

### Protección

- La capa 2 no sobrescribe `tipo_caso_origen = 'manual'` en la ingesta, en una re-corrida ni en `extraer --reset-llm`. Solo lo hace con pedido explícito (`extraer --force`), como dice el informe para las etiquetas manuales.
- Una corrección deja `llm_model = NULL`, de modo que la convención anterior sigue valiendo, y `requiere_revision = false`.

### CLI `revisar-capa2`

- `cola dudas|rechazos`:
  - dudas: primero sin tipo, después `femicidio`, `tentativa`, `contexto`, y dentro de cada grupo las más recientes;
  - rechazos: ordenados por `score_clasificacion` de la capa 1, de mayor a menor, porque son los más probables de ser un error.
- `muestra rechazos --semilla S --n N`: muestra aleatoria reproducible de los rechazos aún no revisados.
- `corregir --id N --tipo T [--fuera-de-jujuy true|false] --origen ... --por ...`:
  - corrige una duda o una clasificación;
  - devuelve un rechazo (`no_aplica` → `relevante`; la próxima ingesta lo indexa);
  - o rechaza una nota (`--tipo no_aplica`).
- `confirmar --id N --origen ... --por ...`: el rechazo era correcto; queda `no_aplica` y pasa a manual.
- `indicadores`:
  - proporción de dudas;
  - rechazos revisados y devueltos, **separados por origen**;
  - tasa de rechazos erróneos con IC exacto 95 % (Clopper-Pearson), calculada solo sobre la muestra aleatoria;
  - matriz anterior → nuevo.
- `exportar --salida RUTA`: correcciones manuales en el formato del set dorado, en un archivo **aparte**.

### Set dorado congelado

`dataset_tipo_caso.csv` (las 73) queda como **versión 1 congelada**: es sobre la que se midieron los F1 del informe (0,928 con la v5; 0,926 y 0,914 con la v6). La exportación nunca lo modifica y se niega a escribir sobre él. Las correcciones nuevas, incluida la 1076, van a una versión posterior en otro archivo.

### Términos

«Rechazo», «duda» y «corrección manual» con el sentido de 4.5.3. `requiere_revision` no cambia de significado.

## Fuera de alcance

- La API HTTP y la interfaz (fase 2).
- Reclasificar en bloque notas existentes: las otras notas del caso María Cash y la 34528 son decisiones de criterio pendientes.
- Cambios al prompt. Las confusiones que salgan de las correcciones alimentan una futura v7, que se adopta solo si no empeora el F1 macro sobre las 73 congeladas.

## Capabilities

### New Capabilities

- `revision-capa2`: corrección humana de dudas y rechazos, su registro de auditoría, muestra aleatoria, indicadores y exportación.

### Modified Capabilities

- `llm-extraction`: la capa 2 respeta `tipo_caso_origen = 'manual'` (incluido `--reset-llm`).
- `cli`: subcomando `revisar-capa2`.

## Impact

- **Migración:** `alembic/versions/0012_revision_capa2.py`.
- **Código:** `storage/models.py`, `storage/repository.py`, `femiscraper/revision.py` (nuevo), `main.py` (CLI).
- **Deploy:** primero la migración (el código viejo la tolera), después el código y el rebuild de `ingest-job` y `femiscraper-mcp`; recrear el MCP con `--no-deps` y reiniciar el chatbot.

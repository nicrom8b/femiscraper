## Context

La capa 2 (`llm/batch.py`, `NoticiaRepository.persistir_extraccion`) asigna `tipo_caso`, marca dudas (`requiere_revision`) y rechaza (`no_aplica`: `irrelevante` y fuera del índice). Lo manual se reconoce hoy por `llm_model IS NULL`: `resetear_extraccion_llm` solo toca `llm_model IS NOT NULL`, y `persistir_extraccion` no pisa un `tipo_caso` existente sin `force`.

Requisitos del informe del TF (sesión `mordor`, 2026-11-22): distinguir de dónde salió cada revisión (muestra aleatoria contra cola priorizada), guardar el valor anterior, no mezclar las 73 doradas con correcciones nuevas y mantener los términos de 4.5.3.

## Goals / Non-Goals

**Goals:** origen explícito del `tipo_caso`; auditoría de cada revisión con valor anterior y origen; CLI para colas, muestra, corrección, confirmación, indicadores y exportación; set dorado v1 intocable.

**Non-Goals:** API HTTP y UI (fase 2); reclasificaciones en bloque; cambios de prompt.

## Decisions

### 1. `tipo_caso_origen` en la nota y `revisiones_capa2` aparte

- `noticias.tipo_caso_origen VARCHAR(10) NOT NULL DEFAULT 'llm'` con `CHECK IN ('llm','manual')`. Un `CHECK` en lugar de un enum de Postgres hace el downgrade trivial. Indica de dónde salió el `tipo_caso` vigente.
- `revisiones_capa2`, tabla de auditoría donde solo se agregan filas:

  | Columna | Tipo |
  |---|---|
  | `id` | BIGSERIAL |
  | `noticia_id` | FK `noticias.id` ON DELETE CASCADE |
  | `accion` | `corregir` \| `confirmar` |
  | `origen` | `muestra_aleatoria` \| `cola_priorizada` \| `puntual` |
  | `semilla` | INT, obligatoria si `origen = 'muestra_aleatoria'` |
  | `clasificacion_anterior`, `tipo_caso_anterior`, `fuera_de_jujuy_anterior`, `llm_model_anterior`, `score_tipo_caso_anterior`, `requiere_revision_anterior` | |
  | `clasificacion_nueva`, `tipo_caso_nuevo`, `fuera_de_jujuy_nuevo` | |
  | `revisado_por` | TEXT NOT NULL |
  | `nota` | TEXT |
  | `revisado_at` | TIMESTAMPTZ default `now()` |

  Los tipos de `*_anterior` y `*_nuevo` son texto. Así sobreviven a cambios de enum y se leen sin joins.

  *Alternativa descartada:* las columnas `revisado_por` y `revisado_at` en `noticias` (la propuesta original). Pierden el valor anterior y la historia, que son justo lo que pide el informe.

- Migración de datos: `UPDATE noticias SET tipo_caso_origen='manual' WHERE llm_model IS NULL AND tipo_caso IS NOT NULL`. No se crean filas de revisión retroactivas: de las 73 doradas no hay valor anterior del modelo. La 1076 se puede registrar después con `corregir`, si Jorge lo pide.

### 2. Protección

- `persistir_extraccion`: si `tipo_caso_origen == 'manual'` y no hay `force`, no escribe nada (hoy ya corta por `tipo_caso` existente; se agrega el caso manual con `tipo_caso` NULL, que no debería existir pero se protege igual). Con `force` escribe y pasa el origen a `llm`.
- `resetear_extraccion_llm`: filtra `tipo_caso_origen = 'llm' AND llm_model IS NOT NULL`.
- `cola_relevantes(solo_pendientes=True)` ya excluye las notas con `tipo_caso`. Una corrección siempre deja `tipo_caso`, así que no hace falta otro filtro (lo cubre un test).
- `cola_jurisdiccion` solo toma `fuera_de_jujuy IS NULL`. Una corrección que fija la jurisdicción no vuelve a la cola. Si la corrección no la fija, la jurisdicción se puede completar después; eso no toca el `tipo_caso`.

### 3. Efecto de una revisión sobre la nota (`NoticiaRepository.registrar_revision`)

Una sola transacción: lee el estado anterior, inserta la fila de auditoría y aplica:

| Acción / tipo nuevo | `clasificacion` | `tipo_caso` | Índice | UFEM |
|---|---|---|---|---|
| `corregir` → `femicidio`/`tentativa` | `relevante` | nuevo | si venía de `no_aplica`: `embedding_at` queda NULL y la próxima ingesta la indexa | se conservan (si venía de rechazo, vacíos) |
| `corregir` → `contexto` | `relevante` | `contexto` | ídem | se borran (invariante: UFEM solo en casos) |
| `corregir` → `no_aplica` | `irrelevante` | `no_aplica` | `quitar_del_indice` | se borran |
| `confirmar` (solo sobre `no_aplica`) | sin cambio | sin cambio | sin cambio | sin cambio |

En todos los casos: `tipo_caso_origen='manual'`, `llm_model=NULL`, `llm_fecha_extraccion=NULL`, `score_tipo_caso=NULL`, `requiere_revision=false`. `fuera_de_jujuy` toma el valor dado; si no se da, se conserva para los tipos con jurisdicción y queda NULL en `no_aplica`.

Validaciones: `confirmar` exige que la nota esté en `no_aplica`; `corregir` exige que la nota tenga `clasificacion` `relevante` o `tipo_caso = 'no_aplica'` (no se usa para clasificar notas que la capa 1 descartó); `origen='muestra_aleatoria'` exige semilla.

### 4. Muestra aleatoria reproducible

`ORDER BY md5(id::text || ':' || semilla)` sobre los rechazos con `tipo_caso_origen = 'llm'`, `LIMIT n`. Es determinista para una misma semilla y un mismo universo, y es el mismo criterio que usa `backfill-historico`. La salida lista los ids. Al registrarlos, la revisión guarda `origen=muestra_aleatoria` y la semilla.

### 5. Indicadores

- Dudas: `requiere_revision` sobre relevantes.
- Rechazos revisados por origen: `confirmar` (rechazo correcto) frente a `corregir` desde `no_aplica` (rechazo erróneo).
- Tasa de rechazos erróneos, solo con `origen=muestra_aleatoria`: k/n con IC exacto 95 % (Clopper-Pearson, por bisección sobre la binomial, sin depender de scipy). La de la cola priorizada se informa aparte y rotulada como sesgada.
- Matriz `tipo_caso_anterior` × `tipo_caso_nuevo` sobre las revisiones.

Verificación: Clopper-Pearson para 2/30 da [0,0082; 0,2207], igual que el informe.

### 6. Exportación

`exportar --salida RUTA` escribe un CSV con las columnas del set dorado (`id, fuente, fecha, url, titulo, contenido, tipo_caso, notas`), con la última revisión por nota. Se niega si `RUTA` resuelve a `dataset_tipo_caso.csv`. `docs/capa2-llm.md` documenta que ese archivo es la versión 1 congelada.

## Risks / Trade-offs

- **`--force` sigue pudiendo pisar lo manual** → es el pedido explícito que prevé el informe. La ayuda del CLI lo advierte.
- **Muestra y universo cambiante**: si entran rechazos nuevos, la misma semilla da otra muestra → el indicador cuenta las revisiones registradas, no recalcula la muestra.
- **`revisado_por` con nombres de personas** → no se publica; el informe no lo usa.

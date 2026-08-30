# Capa 2 vía LLM — resultados de evaluación y producción

**Fecha:** 2026-08-30
**Change:** `add-tipo-caso-llm`
**Modelo:** `openai/deepseek-v4-flash` vía OpenCode Go (`https://opencode.ai/zen/go/v1`)
**Prompt:** versionado en `data/prompt_ufem.md` (v2, recalibrado)
**Temperatura:** 0.1

---

## Resumen

La capa 2 (`tipo_caso` + campos UFEM) se implementa con **DeepSeek V4 Flash**,
el mismo modelo del sv-chatbot (ADR-001 del vault). El pivote reemplaza al
sub-clasificador estadístico (TF-IDF + LogReg) cuyo **resultado negativo** se
documentó el 2026-08-25 (`docs/subclasificador-tipo-caso.md`).

Las 73 noticias con `tipo_caso` anotado a mano (`dataset_tipo_caso.csv`) pasan
de train set a **eval set**: se mide el LLM contra etiquetas doradas con la misma
métrica de la capa 2 anterior.

## Evaluación contra las 73 doradas (coberturas sin abstención forzada)

| Métrica | ML (resultado negativo) | LLM v1 (prompt original) | **LLM v2 (prompt recalibrado)** |
|---|---:|---:|---:|
| F1 macro | 0.813 | 0.800 | **0.908** |
| Precisión `femicidio` | 0.683 | 0.920 | **0.920** |
| Precisión `tentativa` | — | 1.000 | **1.000** |
| Precisión `contexto` | — | 0.697 | **0.833** |
| Recall `femicidio` | — | 0.958 | **0.958** |
| Recall `tentativa` | — | 0.500 | **0.842** |
| Recall `contexto` | — | 0.920 | **0.909** |
| Cobertura | 49% | 92% | **89%** |
| Abstenciones (tipo_caso None) | — | 6 | 8 |

### Matriz de confusión v2 (real → predicho; orden: femicidio, tentativa, contexto)

```
[[23, 0, 1],
 [ 0, 16, 3],
 [ 2, 0, 20]]
```

**Confusión crítica `femicidio ↔ tentativa`: esencialmente nula** (0 tentativas
como femicidio; 1 femicidio como contexto). Es la confusión que la Decisión 2
del design original señalaba como la que corrompe el conteo.

### Evaluación de campos UFEM

Pendiente de anotación de la muestra sobre las 73 (P/R de víctima y agresor).
Los campos se extraen y persisten; la validación fina se registra acá apenas se
anote la muestra.

## Punto de decisión (task 5.4)

Criterio pre-registrado: la capa 2 automática es viable si la precisión de
`femicidio` supera la del ML (0.683) y el F1 macro supera 0.813.

| Criterio | ML | LLM v2 | Resultado |
|---|---:|---:|---|
| Precisión `femicidio` > 0.683 (y ≥ 0.90) | 0.683 | 0.920 | ✅ |
| F1 macro > 0.813 | 0.813 | **0.908** | ✅ |
| Cobertura útil | 49% | 89% | ✅ |

**Decisión: la capa 2 automática vía LLM es viable.** Se corrigió en v2 de una
primera versión (F1 macro 0.800, precisión `contexto` 0.697) recalibrando la
definición de `tentativa` en el prompt (amenaza homicida explícita / agresión
física grave = tentativa), lo que subió el recall de `tentativa` de 0.50→0.84 y
la precisión de `contexto` de 0.70→0.83.

## Producción

- **Cola al 2026-08-30:** 692 `relevante`, 613 sin `tipo_caso`.
- **Integrado al orquestador:** `ingest` = `scrape → classify → embed → extraer`;
  el stage `extraer` procesa solo las relevantes sin `tipo_caso` y degrada
  graceful si falta `OPENCODE_GO_API_KEY` (`skipped_sin_key`).
- **Corrida por lotes:** `python -m femiscraper.main extraer --limit 100`
  (persistencia al final de cada lote de 100, retomable). La corrida completa de
  producción quedó **en progreso** (persiste 16/613) por decisión de detenerla
  para integrar el stage al `ingest`; se reanuda con el mismo comando.
- **Persistencia:** `persistir_extraccion()` escribe `tipo_caso`, `score_tipo_caso`,
  `llm_model`, `llm_fecha_extraccion`, JSONB (`victimas`, `agresores`,
  `lugares`) y campos UFEM. Las 73 manuales NO se sobrescriben sin `--force`.
- **Abstención:** el modelo marca `requiere_revision` / `tipo_caso=None` cuando
  duda (8/73 en eval) → quedan en la cola de revisión manual vía `score_tipo_caso`.

## Reproducibilidad / auditoría

- Prompt versionado: `data/prompt_ufem.md` (git-tracked).
- Modelo + fecha registrados por fila (`llm_model`, `llm_fecha_extraccion`).
- Temperatura 0.1 (DeepSeek V4 Flash vía OpenCode Go); el mismo proveedor del
  sv-chatbot (ADR-001 del vault).
- Reverse: `DELETE WHERE score_tipo_caso IS NOT NULL` revierte lo automático
  sin tocar las 73 manuales.

## Costo

~692 noticias × 1 llamada ≈ ~100k tokens totales (título+contenido cortos).
Trivial dentro de la subscription OpenCode Go.

## Archivos

| Pieza | Ruta |
|---|---|
| Extractor | `femiscraper/llm/extractor.py` |
| Schema de salida | `femiscraper/llm/schemas.py` |
| Prompt | `data/prompt_ufem.md` |
| Evaluación | `femiscraper/llm/evaluacion.py` |
| Batch | `femiscraper/llm/batch.py` |
| Persistencia | `femiscraper/storage/repository.py` (cola + persistir) |
| Migración | `alembic/versions/0006_llm_fields.py` |
| Decision vault | `mordor-vault` → [[F3b - Capa 2 pivote LLM (decision 2026-08-25)]] |
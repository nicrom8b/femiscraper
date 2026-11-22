# Capa 2 vía LLM — resultados de evaluación y producción

**Fecha:** 2026-08-30
**Change:** `add-tipo-caso-llm`
**Modelo:** `openai/deepseek-v4-flash` vía OpenCode Go (`https://opencode.ai/zen/go/v1`)
**Prompt:** versionado en `data/prompt_ufem.md` (v6 desde el 2026-11-15: agrega la jurisdicción; la clasificación es la de la v5. v7 desde el 2026-11-22 10:48: la muerte de una mujer en la atención obstétrica va a duda)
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

| Métrica | ML (negativo) | LLM v1 | LLM v2 | **LLM v5 (actual)** |
|---|---:|---:|---:|---:|
| F1 macro | 0.813 | 0.800 | 0.908 | **0.928** |
| Precisión `femicidio` | 0.683 | 0.920 | 0.920 | **0.962** |
| Precisión `tentativa` | — | 1.000 | 1.000 | **1.000** |
| Precisión `contexto` | — | 0.697 | 0.833 | **0.867** |
| Recall `femicidio` | — | 0.958 | 0.958 | **0.962** |
| Recall `tentativa` | — | 0.500 | 0.842 | **0.810** |
| Recall `contexto` | — | 0.920 | 0.909 | **1.000** |
| Cobertura | 49% | 92% | 89% | **100%** |
| Abstenciones (`tipo_caso` None) | — | 6 | 8 | **0** |
| Rechazos erróneos (`no_aplica`) | — | — | — | **0** |

> [!important] v2 y v5 no se miden sobre la misma base
> El 0.908 de la v2 está calculado sobre **65 de las 73** doradas: las otras 8
> las descartaba como "abstenciones", pero en realidad eran el bug de la §
> siguiente — el modelo devolvía `null` porque el prompt no tenía categoría
> para ellas. La v5 evalúa **las 73** y además corrige 2 etiquetas doradas mal
> puestas. Es mejor en todos los ejes, no solo en el F1.

> [!note] Prompt v6 (2026-11-15): sin regresión medible en la clasificación
> La v6 agrega la jurisdicción (`fuera_de_jujuy`) y no cambia las definiciones
> de `tipo_caso`. Se reevaluó dos veces contra las 73 doradas con
> `openai/deepseek-v4.1-flash` (la v5 se midió con `deepseek-v4-flash`):
>
> | Corrida | F1 macro | Cobertura | Diferencia con la v5 |
> |---|---:|---:|---|
> | 1 | 0.926 | 0.973 | Dos notas de `contexto` sin respuesta: una abstención y un error de tokens agotados |
> | 2 | 0.914 | 1.000 | Una nota de `contexto` predicha como `tentativa` |
>
> Los cinco errores restantes son los mismos de la v5 en las dos corridas (tres
> `tentativa` → `contexto`, una `tentativa` → `femicidio`, un `femicidio` →
> `contexto`). La abstención de la primera corrida no se repitió: es variación
> del modelo. La única nota inestable es la 65 del dataset («Madre e hijo irán a
> juicio por un caso de trata de persona», `contexto`): error de tokens en la
> primera corrida y `tentativa` en la segunda. Con una sola nota y un cambio
> simultáneo de versión del modelo no se puede atribuir al prompt.

> [!note] Prompt v7 (desplegado el 2026-11-22 10:48, `ad91327`): muerte de una mujer en la atención obstétrica → duda
> La v7 manda a duda (`tipo_caso: null` + `requiere_revision: true`) la muerte de una mujer en su
> atención obstétrica o reproductiva con denuncia, imputación o reclamo de justicia, incluidas las
> notas de seguimiento (regla 11 del protocolo, sesión B1 del 12/10: «revisión humana caso por
> caso»). Aclara que el ejemplo de `no_aplica` «muerte de un bebé en un hospital» no la cubre. El
> resto de las definiciones no cambia. Dos corridas contra las 73 doradas (v1 congelado) con
> `openai/deepseek-v4.1-flash`, umbral 0,6 (`docs/eval_capa2_v7_2026-11-22_run{1,2}.json`):
>
> | Corrida | F1 macro | P `femicidio` | R `tentativa` | Cobertura | Rechazos erróneos |
> |---|---:|---:|---:|---:|---:|
> | 1 | 0.927 | 0.962 | 0.810 | 0.986 (1 abstención) | 0 |
> | 2 | 0.928 | 0.962 | 0.810 | 1.000 | 0 |
>
> Los cinco errores son los mismos de la v5 y la v6 (tres `tentativa` → `contexto`, una
> `tentativa` → `femicidio`, un `femicidio` → `contexto`); la abstención de la corrida 1 es una
> nota de `contexto`. Ninguna dorada es de violencia obstétrica, así que la regla no se ejercita
> en este conjunto: se probó en seco sobre notas de producción (sin escribir):
>
> | Nota | v6 | v7 |
> |---|---|---|
> | 34528 Yamila Chaves (pedido de justicia) | `no_aplica` 0,90 | duda |
> | 35997 Yamila Cháves (marcha) | `no_aplica` 0,82 | duda |
> | 52990 Caso Yamila Chávez (junta médica) | `contexto` 0,82 | duda |
> | 67645 muerte de un bebé (control) | `no_aplica` | `no_aplica` |
> | 71142 muerte de una beba, madre detenida (control) | `no_aplica` | `no_aplica` |
> | 74970 necrosis tras implante anticonceptivo, sin muerte | `no_aplica` | `contexto` con revisión |
>
> Efecto colateral: la 74970 (violencia reproductiva sin muerte, fuera del alcance de la regla)
> dejó de ser rechazo. La v7 rige para lo que entra después de desplegarla: las notas ya
> procesadas no se reclasifican solas (se corrigen con `revisar-capa2`).

### Matriz de confusión v5 (real → predicho; orden: femicidio, tentativa, contexto)

```
[[25,  0,  1],
 [ 1, 17,  3],
 [ 0,  0, 26]]
```

**Confusión crítica `femicidio ↔ tentativa`: 1 caso** (una tentativa leída como
femicidio: un adolescente que apuñaló a su madre, que sobrevivió). Es la
confusión que la Decisión 2 del design original señalaba como la que corrompe el
conteo, y se mantiene marginal. El punto más débil es el **recall de
`tentativa` (0.810)**: 3 tentativas caen a `contexto`.

### Correcciones al eval set

Las doradas se contradecían: **6** notas de la cobertura judicial del femicidio
de Tamara Fierro etiquetadas `femicidio` y **2** casi idénticas como `contexto`.
Por decisión de la Dra. Gómez (2026-08-30) la cobertura judicial de un femicidio
confirmado es `femicidio`, así que los ids **2467** y **2478** se corrigieron.
Distribución final: **26 femicidio / 21 tentativa / 26 contexto**.

> [!important] Set dorado v1 congelado
> `dataset_tipo_caso.csv` (estas 73) es la **versión 1 congelada**: sobre ella se midieron
> todos los F1 de este documento y del informe (0,928 con la v5; 0,926 y 0,914 con la v6).
> No se modifica. Las correcciones de producción (`revisar-capa2`, incluida la nota 1076)
> se exportan a un archivo aparte (`revisar-capa2 exportar --salida ...`), que es la base de
> una versión posterior del conjunto. `exportar` se niega a escribir sobre el v1.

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
- **Tres salidas** (migración `0007`): clasificación (`femicidio`/`tentativa`/
  `contexto`, queda `relevante` e indexada), **rechazo** (`no_aplica` → degrada a
  `irrelevante` y borra el embedding, sale del índice RAG) y **duda**
  (`tipo_caso=NULL` + `requiere_revision=true`, va a revisión manual).
- **La capa 2 es también el segundo filtro** (decisión de dirección 2026-08-30):
  cuando detecta un falso positivo de la capa 1, lo corrige. El `tipo_caso`
  `no_aplica` se conserva para que el rechazo sea auditable y reversible.
- **Umbral:** `LLM_UMBRAL_CONFIANZA = 0.6`. Estuvo en 0.0 hasta el 2026-08-30
  (código y `.env` del server), con lo cual la abstención por duda era
  inalcanzable: `confianza < 0.0` nunca se cumple.

## Corrida de producción completa (2026-08-30)

619 noticias, 7 lotes de 100, **2 h 49 min, cero errores**.

| `tipo_caso` | Manual | LLM | Total |
|---|---:|---:|---:|
| `no_aplica` | 0 | 244 | **244** |
| `contexto` | 26 | 187 | 213 |
| `femicidio` | 26 | 158 | **184** |
| `tentativa` | 21 | 28 | 49 |
| duda | 0 | 2 | 2 |

**El 39,4 % de lo que la capa 1 marcaba como `relevante` no era del tema.**
Corpus `relevante` 692 → **448**; índice RAG 689 → **445** (−35 %).

Tasa de rechazo por lote: 49 / 40 / 38 / 51 / 32 / 30 / 21 % — alta en lo
reciente y decreciente hacia atrás (la cola se ordena por `fecha DESC`).

### Los nombres de víctima no están alucinados

Verificado en SQL sobre el corpus: **los 35 nombres identificados en noticias
`femicidio` aparecen textualmente en la nota de origen** (los otros son "sin
identificar"). La alucinación aparecía solo donde el prompt ya prohibía extraer
—sobre `contexto` y `no_aplica`, 4 casos, 3 de ellos con el nombre "María" que
no figura en ningún texto— y se cortó en el código (migración `0008`).

### El conteo de casos requiere resolución de entidades

184 notas de `femicidio` → **49 nombres distintos** + 15 "sin identificar", y
esos 49 todavía colapsan: *Tamara Fierro* / *Tamara Soledad Fierro*, *Daniela
Mamaní* / *Daniela Araceli Mamani*, y un campo con tres víctimas dentro
(*"Lara Gutiérrez, Morena Verdi y Brenda del Castillo"*). El orden real de casos
es **40 y pico**. `femicidios_confirmados()` cuenta **notas**, no casos.

## Jurisdicción (`fuera_de_jujuy`, 2026-11-15)

Los medios jujeños cubren también hechos de otras provincias. Hasta el
2026-11-15 el prompt pedía dejar esas notas sin marcar y nada las distinguía en
el corpus. Desde el cambio `marcar-fuera-de-jujuy` se conservan y se marcan:

| `fuera_de_jujuy` | Significado |
|---|---|
| `true` | El hecho que cubre la nota ocurrió fuera de la provincia de Jujuy |
| `false` | Ocurrió en Jujuy |
| `NULL` | Sin determinar: la nota no fue evaluada, o el texto no permite ubicar el hecho |

- Cuenta **el lugar del hecho**, no el del juicio ni el origen de la víctima.
- Vale para `femicidio`, `tentativa` y `contexto`; queda en `NULL` en `no_aplica`
  y en las abstenciones.
- `NULL` no se trata como «fuera»: el filtro `fuera_de_jujuy=false` del servidor
  MCP devuelve las notas en `false` y en `NULL`.
- La capa 2 lo completa en la misma llamada que el `tipo_caso` (prompt v6). Las
  notas ya extraídas se completaron con el comando `jurisdiccion`, que usa un
  prompt corto (`data/prompt_jurisdiccion.md`) y no toca `tipo_caso` ni los
  campos UFEM. La definición del campo es la misma en los dos prompts.

```bash
uv run python -m femiscraper.main jurisdiccion --dry-run
uv run python -m femiscraper.main jurisdiccion --limit 20
uv run python -m femiscraper.main jurisdiccion            # 4 llamadas en paralelo
```

## Reproducibilidad / auditoría

- Prompt versionado: `data/prompt_ufem.md` (git-tracked).
- Modelo + fecha registrados por fila (`llm_model`, `llm_fecha_extraccion`).
- Temperatura 0.1 (DeepSeek V4 Flash vía OpenCode Go); el mismo proveedor del
  sv-chatbot (ADR-001 del vault).
- Reverse: `extraer --reset-llm` revierte lo automático (`tipo_caso_origen = 'llm'`
  con `llm_model` cargado) sin tocar las correcciones manuales.

## Revisión humana (`revisar-capa2`, migración 0012)

Términos de la sección 4.5.3 del informe: **rechazo** (`no_aplica`), **duda**
(`requiere_revision`) y **corrección manual** (`tipo_caso_origen = 'manual'`).

```bash
# Colas: dudas (sin tipo primero, luego femicidio, tentativa, contexto) y
# rechazos (por score de la capa 1, los más probables de ser un error primero)
uv run python -m femiscraper.main revisar-capa2 cola dudas --limit 20
uv run python -m femiscraper.main revisar-capa2 cola rechazos --limit 20

# Muestra aleatoria reproducible de rechazos sin revisar (para la tasa sin sesgo)
uv run python -m femiscraper.main revisar-capa2 muestra rechazos --semilla 20261122 --n 30

# Corregir una duda, devolver un rechazo o rechazar a mano
uv run python -m femiscraper.main revisar-capa2 corregir --id 1076 --tipo contexto \
    --fuera-de-jujuy true --origen puntual --por jr --nota "caso María Cash"
# Confirmar un rechazo de la muestra
uv run python -m femiscraper.main revisar-capa2 confirmar --id 1234 \
    --origen muestra_aleatoria --semilla 20261122 --por jr

uv run python -m femiscraper.main revisar-capa2 indicadores
uv run python -m femiscraper.main revisar-capa2 exportar --salida dataset_tipo_caso_correcciones.csv
```

- Toda revisión deja la nota `manual`, sin `llm_model` ni score, y con `requiere_revision = false`.
  Devolver un rechazo la pasa a `relevante` y la próxima ingesta la indexa. Rechazar a mano la saca
  del índice. `contexto` y `no_aplica` borran los campos UFEM.
- Cada revisión queda en `revisiones_capa2` con el estado anterior y su origen.
- **La tasa de rechazos erróneos se lee solo sobre `muestra_aleatoria`:** devueltos / revisados
  con IC exacto 95 % (Clopper-Pearson). La cola priorizada empieza por los más probables de ser un
  error, así que su proporción está sesgada hacia arriba y se informa aparte. Referencia del informe
  (5.3.2): 2 de 30 (6,7 %; IC 0,8 % a 22,1 %), muestra aleatoria de la corrida del 2026-08-30,
  adjudicada por la co-directora; esas 30 revisiones son anteriores a la tabla y no están cargadas.
- `revisado_por` es para trazabilidad interna; no se publica.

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
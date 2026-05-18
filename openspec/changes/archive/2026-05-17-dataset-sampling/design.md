## Context

El proyecto almacena artículos de prensa en la tabla `noticias` (PostgreSQL). Para entrenar el clasificador de femicidios (F3), un anotador humano necesita revisar un subconjunto de artículos y asignar una etiqueta (`femicidio`, `tentativa`, `irrelevante`). Sin un mecanismo de exportación, este paso sería manual y no reproducible.

El muestreo debe ser estratificado por fuente para evitar que el clasificador aprenda el estilo de redacción de un medio en lugar del contenido.

## Goals / Non-Goals

**Goals:**
- Exportar un CSV reproducible (seed fijo) con N artículos por fuente
- El CSV incluye columnas vacías para que el anotador complete `etiqueta` y `notas`
- Encoding UTF-8 BOM para compatibilidad con Excel y Google Sheets
- Integración como subcomando `sample` en el CLI existente

**Non-Goals:**
- Importación del CSV etiquetado de vuelta a la BD (pertenece a F3)
- Deduplicación entre rondas de muestreo
- Muestreo ponderado por fecha u otras dimensiones

## Decisions

### Acceso a datos vía NoticiaRepository (no Session directa)

**Decisión:** Agregar `NoticiaRepository.muestrear_fuente(fuente, n, seed) -> list[Noticia]` y que `DatasetSampler` reciba un `NoticiaRepository` (no una `Session`).

**Alternativa considerada:** `DatasetSampler(session: Session, ...)` con queries SQLAlchemy directas — más directo pero rompe la regla declarada en `openspec/specs/storage.md`:
> Toda fase del sistema (F2 scraping, F3 NLP, F4 embedding, F5 RAG, F6 MCP) accede a los datos exclusivamente a través de `NoticiaRepository` — nunca directamente a las tablas.

**Rationale:** Mantener la regla evita que el sampler dependa del schema concreto y deja el muestreo disponible para reuso desde notebooks de F3 sin construir queries propias. El método `muestrear_fuente` queda genérico (no conoce el listado de fuentes del proyecto); el sampler itera sobre `_SCRAPER_FACTORIES.keys()` y llama una vez por fuente.

### Muestreo en Python vs SQL TABLESAMPLE

**Decisión:** Dentro de `muestrear_fuente`, traer todos los IDs de la fuente y hacer `random.sample` en Python con el seed dado.

**Alternativa considerada:** `ORDER BY RANDOM()` en SQL — más simple pero no reproducible con seed.

**Rationale:** La reproducibilidad con seed es requisito explícito del spec. Python `random.seed` + `random.sample` garantiza el mismo resultado para el mismo seed. El volumen esperado (< 10 000 artículos por fuente en esta fase) no justifica optimización SQL.

### Módulo separado `femiscraper/dataset/`

**Decisión:** Nuevo subpaquete `dataset/` con `sampler.py`.

**Alternativa considerada:** Agregar la lógica directamente en `main.py` — más rápido pero mezcla responsabilidades.

**Rationale:** El clasificador (F3) reutilizará este módulo. Separarlo facilita la importación desde notebooks y scripts de entrenamiento sin depender del CLI.

### Truncado de contenido a 1000 caracteres

**Decisión:** Aplicado al escribir el CSV, no al leer de la BD.

**Rationale:** El campo `contenido` en la BD conserva el texto completo. El truncado es solo cosmético para facilitar lectura en planilla. Esto evita pérdida de datos si el CSV se reutiliza para otro propósito.

### Listado de fuentes desde `_SCRAPER_FACTORIES`

**Decisión:** Cuando `--fuente` no se especifica, el sampler itera sobre las keys de `_SCRAPER_FACTORIES` (las 10 fuentes del proyecto).

**Alternativa considerada:** `SELECT DISTINCT fuente FROM noticias` — solo muestrea lo que ya tiene datos.

**Rationale:** Iterar sobre las 10 fuentes hace visible cuándo una fuente está vacía (warning en el resumen), lo cual es información útil para el anotador. Si se usa `DISTINCT`, una fuente que nunca scrapeó pasa silenciosamente.

## Risks / Trade-offs

- **Fuentes con pocos artículos** → El sampler toma todos los disponibles y emite warning. No es un error. El anotador puede solicitar más datos scrapeados antes de etiquetar.
- **Fuente vacía (0 artículos)** → `muestrear_fuente` retorna `[]` y el sampler agrega un warning. No es un error.
- **CSV sin esquema formal** → Si el modelo `Noticia` cambia columnas, el CSV también cambia. Mitigación: las columnas del CSV están explícitamente definidas en el spec, no derivadas del modelo.
- **Sin validación del CSV importado** → El flujo de importación (F3) deberá validar que las etiquetas sean del vocabulario esperado. Fuera del scope de este change.

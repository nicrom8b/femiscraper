## Why

La capa 2 clasifica cada noticia relevante en `femicidio`, `tentativa` o `contexto` (`tipo_caso`,
F1 macro 0,928), pero **ninguna tool del MCP lo expone**: no aparece en los snippets ni se puede
filtrar por él. El chatbot Siempre Vivas, que es quien genera las respuestas, recibe las noticias
relevantes de todo tipo y tiene que adivinar por el texto cuáles son femicidios.

La evaluación de la generación del 2026-10-12 (13 preguntas fijas contra el chatbot en producción,
revisadas contra el corpus) muestra el costo:

- **"¿Cuáles fueron los últimos femicidios en Jujuy?"** — en una corrida incluyó un caso de mayo de
  2025 y omitió uno de octubre de 2026. `listar_por_filtros` ya ordena por fecha, pero sin filtro
  por tipo devuelve también las notas de `contexto` (marchas, políticas, juicios de otras
  provincias), y el modelo arma la lista mezclando.
- **"¿Cuántos femicidios hubo en Jujuy en 2025?"** — contó como femicidio "en la provincia" un caso
  ocurrido en Buenos Aires.

Hoy la clasificación de la capa 2 se calcula, se persiste y se valida, pero no llega a la
generación. Este change cierra ese circuito.

## What Changes

- **`NoticiaSnippet`** (`mcp_server/schemas.py`) suma `tipo_caso: str | None` y
  `requiere_revision: bool`. Lo heredan
  `NoticiaSnippetRanked` y `NoticiaCompleta`, así que aparece en las cuatro tools que devuelven
  noticias (`buscar_noticias`, `consultar_caso`, `listar_por_filtros`, `buscar_texto`).
- **Filtro `tipo_caso: list[str] | None`** en `buscar_noticias` y `listar_por_filtros`, validado
  contra `femicidio`, `tentativa`, `contexto` (mismo patrón que `clasificacion`).
  - `RAGFilters` (`rag/filters.py`) y el retriever, para `buscar_noticias`.
  - `NoticiaRepository.listar_por_filtros` (`storage/repository.py`), para `listar_por_filtros`.
- **Descripciones de las tools** actualizadas para que el modelo sepa que existe el filtro y qué
  significa cada valor. Es lo único que el chatbot lee para decidir cómo llamar a la tool.
- Tests en `tests/mcp_server/` y `tests/rag/` para el campo y el filtro.

### Fuera de alcance

- **Agregados por `tipo_caso` en `estadisticas`.** Un conteo por tipo devuelve **notas, no casos**
  (248 notas `femicidio` ≈ 40 casos reales). Exponerlo invita al chatbot a responder "hubo 248
  femicidios". Queda bloqueado hasta `add-caso-entity` (resolución de entidades).
- **La corrección de las dudosas** y la mejora del prompt: change aparte `revisar-capa2` (ver abajo).
- **El cambio del lado del chatbot** (una línea en el system prompt o en la skill
  `fuentes-femiscraper` para usar el filtro). Vive en el repo `siempre-vivas/chatbot`.

## Decisiones (2026-10-12)

1. **Las notas dudosas se exponen.** Son 52 de 717 relevantes: 13 en las que el modelo se abstuvo
   (confianza < 0,6, ya tienen `tipo_caso = null`) y 39 con tipo asignado que el propio modelo marcó
   como dudosas (20 `femicidio`, 16 `contexto`, 3 `tentativa`). Se exponen con su `tipo_caso` y con
   `requiere_revision: true`, para que el chatbot pueda decir "posible femicidio, en revisión".
   Ocultarlas sacaría 20 notas de femicidio de las búsquedas: para un observatorio, perder un caso
   cuesta más que mostrar uno dudoso (mismo criterio que la capa 1).
2. **`score_tipo_caso` no se expone.** `requiere_revision` ya marca la duda en una forma que el
   modelo usa mejor, y el score confunde: entre las dudosas va de 0,35 a 0,95. Cómo corregir las
   dudosas y mejorar la capa 2 se resuelve en un change aparte (ver abajo).
3. **El filtro no excluye nada por defecto.** Sin `tipo_caso` las tools devuelven lo mismo que hoy.
   La descripción de la tool le indica al modelo cuándo usarlo ("para preguntas sobre casos, usá
   `tipo_caso: [femicidio, tentativa]`").

## Trabajo relacionado: corregir las dudosas y mejorar la capa 2 (change aparte)

No entra en este change, pero es la respuesta a "¿cómo se corrigen después?". Quedó escrito en
dos changes: `revisar-capa2` (este repo: datos, protección, API de revisión, CLI) y
`staff-revision-capa2` (repo `siempre-vivas/chatbot`: la vista para el staff). Resumen:

1. **Corregir.** Un subcomando `revisar-capa2` que liste la cola en orden de prioridad (primero las
   13 sin tipo y las 20 `femicidio` dudosas, que son las que más afectan las respuestas) y permita
   fijar el tipo de una noticia: `--id N --tipo femicidio`. Pone `requiere_revision = false` y
   registra quién y cuándo. Los criterios son los que fije la co-directora (sesión B1).
2. **Proteger la corrección.** Hoy la ingesta diaria solo procesa noticias nuevas
   (`solo_pendientes`), así que una corrección no se pisa en el día a día. Pero **una re-corrida
   completa de la capa 2 sí la pisa**, porque no hay forma de distinguir un `tipo_caso` corregido a
   mano de uno del modelo. Hace falta una columna `tipo_caso_origen` (`llm` / `manual`, migración) y
   que la capa 2 nunca sobrescriba las `manual`.
3. **Mejorar el modelo con las correcciones.** Cada corrección es un caso difícil verificado: se
   suma al set dorado (`dataset_tipo_caso.csv`, hoy 73 noticias) y las confusiones que se repiten
   pasan como ejemplos al prompt (v6). Se adopta el prompt nuevo solo si `scripts/evaluar_capa2.py`
   no empeora el F1 macro (0,928) sobre el set dorado ampliado.
4. **Medir.** La proporción de dudosas (hoy 52 / 717 = 7,3 %) como indicador: si baja con los
   prompts nuevos, la capa 2 mejora; si sube con el corpus, aparecen tipos de nota que el protocolo
   no contempla.

## Capabilities

### Modified Capabilities

- `mcp-server`: los snippets incluyen `tipo_caso` y las tools de búsqueda y listado aceptan un
  filtro por él. El spec vigente está en `changes/archive/2026-07-26-add-mcp-server/specs/mcp-server/`
  y **no se sincronizó a `openspec/specs/`**: este change debería sincronizarlo al archivarse.
- `rag-retrieval`: `RAGFilters` acepta `tipo_caso`. El spec vive en el change activo
  `add-rag-retrieval`, todavía sin archivar.

## Impact

- **Código:** `femiscraper/mcp_server/schemas.py`, `femiscraper/mcp_server/server.py`,
  `femiscraper/rag/filters.py`, el retriever, `femiscraper/storage/repository.py`.
- **Contrato del MCP:** compatible hacia atrás. Se suma un campo y un parámetro opcional; ningún
  consumidor actual se rompe.
- **Deploy:** rebuild de la imagen `femiscraper-mcp`, que hoy es del 2026-08-16. Recrear el
  contenedor corta brevemente al chatbot. Desde el 2026-10-12 el chatbot reintenta la conexión al
  arrancar, pero **no está verificado** que se reconecte si el MCP se reinicia con el chatbot ya
  corriendo: correr la prueba de humo (`chatbot/e2e/smoke.mjs`) después del deploy y, si falla,
  reiniciar `chatbot-api`.
- **Evaluación:** re-correr `scripts/evaluar_generacion_chatbot.py` (P06 y P07) para medir el efecto.
- **Sin migración:** `tipo_caso` ya existe en `noticias`.

## Why

La capa 2 clasifica cada noticia relevante en `femicidio`, `tentativa` o `contexto` (`tipo_caso`,
F1 macro 0,928), pero **ninguna tool del MCP lo expone**: no aparece en los snippets ni se puede
filtrar por él. El chatbot Siempre Vivas, que es quien genera las respuestas, recibe las noticias
relevantes de todo tipo y tiene que adivinar por el texto cuáles son femicidios.

La evaluación de la generación del 2026-10-12 (13 preguntas fijas contra el chatbot en producción,
revisadas contra el corpus) muestra el costo:

- **"¿Cuáles fueron los últimos femicidios en Jujuy?"**: en una corrida incluyó un caso de mayo de
  2025 y omitió uno de octubre de 2026. `listar_por_filtros` ya ordena por fecha, pero sin filtro
  por tipo devuelve también las notas de `contexto` (marchas, políticas, juicios de otras
  provincias), y el modelo arma la lista mezclando.
- **"¿Cuántos femicidios hubo en Jujuy en 2025?"**: contó como femicidio "en la provincia" un caso
  ocurrido en Buenos Aires.

La prueba del 2026-10-25 con el corpus histórico (19.834 noticias, 2.398 relevantes: 847
`femicidio`, 250 `tentativa`, 1.296 `contexto`, 5 abstenciones) muestra además que **el agente no
puede saber si una lista está completa**:

- **"¿Qué femicidios hubo en Jujuy en 2022?"**: 62 s y 677 fuentes, contra 7–8 s de las preguntas
  por un caso puntual. Cada consulta al MCP tardó 40–70 ms; el tiempo se fue en ~13 rondas
  secuenciales del agente partiendo 2022 por meses, con 3–6 s de razonamiento entre rondas.
  `buscar_noticias` devuelve un top-k y nunca dice si hay más; `listar_por_filtros` trae las ~320
  relevantes de 2022 mezcladas (`limit` 50) y su `total` es la cantidad devuelta, no la real.
  Además respondió con un conteo ("seis femicidios"), que la decisión B1 descarta: el corpus tiene
  notas, no casos.
- Las tools **no tienen descripción** (las funciones no tienen docstring): el modelo decide cómo
  llamarlas solo por el nombre y los parámetros.

Hoy la clasificación de la capa 2 se calcula, se persiste y se valida, pero no llega a la
generación. Este change cierra ese circuito y hace que "listar los femicidios de un período" se
resuelva en una o dos llamadas.

## What Changes

- **`NoticiaSnippet`** (`mcp_server/schemas.py`) suma `tipo_caso: str | None` y
  `requiere_revision: bool` (NULL en la base → `false`). Lo heredan `NoticiaSnippetRanked` y
  `NoticiaCompleta`, así que aparece en las cuatro tools que devuelven noticias.
- **Filtro `tipo_caso: list[str] | None`** en `buscar_noticias` y `listar_por_filtros`, validado
  contra `femicidio`, `tentativa`, `contexto`. Incluye también las abstenciones de la capa 2
  (`tipo_caso` NULL con `requiere_revision`), que pueden ser de cualquier tipo.
  - `RAGFilters` (`rag/filters.py`) y `NoticiaRepository.buscar_por_similitud`, para `buscar_noticias`.
  - `NoticiaRepository.listar_por_filtros`, para `listar_por_filtros`.
- **`listar_por_filtros` paginado y con total real.** Devuelve `ListaPaginadaResult`
  (`total`, `offset`, `n_resultados`, `hay_mas`, `docs`): `total` pasa a ser el conteo de la base
  (`NoticiaRepository.contar_por_filtros`), se suma `offset`, `limit` se acota a 1–200 y el orden
  desempata por `id` para que las páginas no se pisen. En el listado el snippet baja a 200
  caracteres: los 118 femicidios de 2022 entran en una llamada de ~63 KB.
- **Descripciones de las tools** (docstrings, que FastMCP publica como `description`): cuándo usar
  cada una, qué significa cada `tipo_caso`, cómo leer `requiere_revision`, que para enumerar un
  período se usa `listar_por_filtros` con `tipo_caso` y fechas sin partirlo en meses, y que son
  **notas, no casos**: no se convierten en conteos (`estadisticas` lo advierte también).
- **`Retriever.retrieve` recibe `top_k` por llamada.** La tool mutaba `_top_k` del singleton
  compartido, una carrera cuando el agente llama en paralelo. `buscar_noticias` valida `top_k`
  (1–100) y responde `ToolError` si está fuera de rango.
- Tests en `tests/mcp_server/`, `tests/rag/` y `tests/storage/`.

### Fuera de alcance

- **Agregados por `tipo_caso` en `estadisticas`.** Un conteo por tipo devuelve **notas, no casos**
  (847 notas `femicidio` en todo el corpus). Exponerlo invita al chatbot a responder "hubo 847
  femicidios". Queda bloqueado hasta `add-caso-entity` (resolución de entidades).
- **Agrupar notas por caso.** El listado devuelve notas; el agente las agrupa por víctima y fecha.
  Lo resuelve `add-caso-entity`.
- **Filtrar por provincia.** `departamento` lo extrae el NER, falta en el 70 % de las relevantes y
  trae valores de otras provincias ("Florencio Varela"). La descripción le dice al modelo que no lo
  use para preguntas sobre toda la provincia; el caso de Buenos Aires contado como jujeño no se
  resuelve acá.
- **La corrección de las dudosas** y la mejora del prompt: change aparte `revisar-capa2`.
- **El cambio del lado del chatbot** (skill `fuentes-femiscraper`). Vive en el repo
  `siempre-vivas/chatbot`; la propuesta concreta está en `design.md`.

## Decisiones

1. **Las notas dudosas se exponen** (2026-10-12). Se exponen con su `tipo_caso` y con
   `requiere_revision: true`, para que el chatbot pueda decir "posible femicidio, en revisión".
   Ocultarlas sacaría notas de femicidio de las búsquedas: para un observatorio, perder un caso
   cuesta más que mostrar uno dudoso (mismo criterio que la capa 1). Hoy son 220 relevantes
   marcadas (83 `femicidio`, 26 `tentativa`, 111 `contexto`) más 5 abstenciones.
2. **`score_tipo_caso` no se expone** (2026-10-12). `requiere_revision` ya marca la duda en una
   forma que el modelo usa mejor, y el score confunde: entre las dudosas va de 0,35 a 0,95.
3. **El filtro no excluye nada por defecto** (2026-10-12). Sin `tipo_caso` las tools devuelven lo
   mismo que hoy.
4. **Las abstenciones entran en todo filtro por `tipo_caso`** (2026-10-25). Una nota sin tipo y en
   revisión puede ser un femicidio; por la decisión 1, se muestra marcada en vez de perderse.
5. **`total` real y paginación en vez de subir el `limit`** (2026-10-25). Lo que hace dar vueltas al
   agente no es el tamaño de la página sino no saber si terminó. Con `total` y `hay_mas` sabe en la
   primera llamada cuántas notas quedan.
6. **Snippet de 200 caracteres en el listado** (2026-10-25). Para enumerar alcanza el título y el
   arranque de la nota; el texto completo está en `consultar_caso`. `buscar_noticias` mantiene 500.

Detalle de cada decisión y alternativas descartadas en `design.md`.

## Trabajo relacionado: corregir las dudosas y mejorar la capa 2 (change aparte)

No entra en este change. Quedó escrito en `revisar-capa2` (este repo: datos, protección, API de
revisión, CLI) y `staff-revision-capa2` (repo `siempre-vivas/chatbot`: la vista para el staff):
corregir la cola de dudosas con un subcomando, proteger las correcciones con una columna
`tipo_caso_origen` (`llm` / `manual`) para que una re-corrida de la capa 2 no las pise, sumar cada
corrección al set dorado y medir la proporción de dudosas como indicador.

## Capabilities

### Modified Capabilities

- `mcp-server`: los snippets incluyen `tipo_caso` y `requiere_revision`; `buscar_noticias` y
  `listar_por_filtros` filtran por `tipo_caso`; `listar_por_filtros` pagina y devuelve el total
  real; las tools tienen descripción. El spec vigente está en
  `changes/archive/2026-07-26-add-mcp-server/specs/mcp-server/` y **no se sincronizó a
  `openspec/specs/`**: este change debería sincronizarlo al archivarse.
- `rag-retrieval`: `RAGFilters` acepta `tipo_caso` y `Retriever.retrieve` recibe `top_k` por
  llamada. El spec vive en el change activo `add-rag-retrieval`, todavía sin archivar.

## Impact

- **Código:** `femiscraper/mcp_server/schemas.py`, `femiscraper/mcp_server/server.py`,
  `femiscraper/rag/filters.py`, `femiscraper/rag/retriever.py`,
  `femiscraper/storage/repository.py`.
- **Contrato del MCP:** compatible hacia atrás salvo en `listar_por_filtros`: `total` pasa de "las
  devueltas" al conteo real, el snippet se acorta y `limit` fuera de 1–200 da error. El chatbot
  lee `docs` (`structuredContent.docs`), que no cambia de forma.
- **Deploy:** rebuild de la imagen `femiscraper-mcp` (~5,4 GB; después `docker builder prune -f`).
  Al recrear el MCP hay que **reiniciar `chatbot-api`**: el chatbot no se reconecta solo (confirmado
  en el repo del chatbot, "Session not found"). Es una excepción al congelamiento hasta la entrega
  (13/11) y requiere el OK de Jorge.
- **Evaluación:** re-correr `scripts/evaluar_generacion_chatbot.py` con las 4 preguntas del
  histórico (h1–h4) y con P06/P07 de la evaluación del 2026-10-12.
- **Resultado (desplegado el 2026-10-25):** h2 bajó de 61,5 s y ~13 rondas a 18,9 s y 2 rondas,
  con las mismas seis víctimas; h1, h3 y h4 sin cambios relevantes. Detalle en
  `docs/eval-mcp-tipo-caso-2026-10-25.md`.
- **Sin migración:** `tipo_caso` y `requiere_revision` ya existen en `noticias`.

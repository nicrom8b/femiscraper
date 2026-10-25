# Design — exponer-tipo-caso-mcp

## Contexto

El agente del chatbot (Strands, DeepSeek V4 Flash con razonamiento) decide qué tool del MCP llamar
leyendo solo su nombre, su descripción y el schema de parámetros. Hasta este change las cinco
tools no tenían descripción, ninguna filtraba por `tipo_caso` y ninguna decía cuántos resultados
quedaban afuera. Ante "¿qué femicidios hubo en 2022?" el agente no tenía forma de terminar: pedía
una página, no sabía si era todo y volvía a pedir partiendo el período.

Datos de producción del 2026-10-25 (solo lectura) que fijan los números de este diseño:

| Año | `femicidio` | `tentativa` | `contexto` | abstenciones |
|---|---|---|---|---|
| 2021 | 95 | 39 | 157 | 0 |
| 2022 | 117 | 39 | 163 | 1 |
| 2023 | 110 | 30 | 185 | 3 |
| 2024 | 75 | 21 | 246 | 1 |
| 2025 | 244 | 18 | 194 | 0 |
| 2026 | 206 | 103 | 351 | 0 |

`requiere_revision` es `true` en 220 relevantes con tipo y en las 5 abstenciones, `false` en las
asignadas sin duda y NULL en las 73 etiquetadas a mano (`llm_model IS NULL`). Las 1.054 `no_aplica`
son todas `irrelevante`.

## Decisiones

### D1. `requiere_revision` como `bool`, NULL → `false`

La columna admite NULL (etiquetas manuales, noticias que no pasaron por la capa 2). Para el modelo
"no está en duda" y "nunca estuvo en duda" son lo mismo. Un `bool` sin tres estados es más fácil
de leer. `tipo_caso` sí queda `str | None`: el NULL distingue "sin clasificar" y la abstención.

### D2. El filtro incluye las abstenciones

`tipo_caso IN (...) OR (tipo_caso IS NULL AND requiere_revision AND clasificacion = 'relevante')`.
Una abstención puede ser de cualquier tipo, así que se suma a cualquier filtro, también a
`["contexto"]`. Se llega a ella solo por estar marcada; las relevantes que nunca pasaron por la
capa 2 (`requiere_revision` NULL) no entran.

*Alternativa descartada:* un valor extra `"en_revision"` en `tipo_caso`. Obliga al modelo a
acordarse de pedirlo; con 5 notas hoy, el costo de mostrarlas siempre es mínimo y se evita perder
un caso.

`no_aplica` no es un valor válido del filtro: son noticias irrelevantes y filtrarlas no responde
ninguna pregunta del chatbot. Sigue apareciendo como valor de `tipo_caso` si una nota irrelevante
llega a un resultado (por ejemplo con `clasificacion=["irrelevante"]`).

### D3. `ListaPaginadaResult` en vez de cambiar `ListaResult`

`listar_por_filtros` devuelve un schema nuevo con `total` (conteo real), `offset`, `n_resultados`
y `hay_mas`. `buscar_texto` sigue con `ListaResult`, donde `total` es la cantidad devuelta: hacer
el conteo real ahí implica un `ILIKE` completo extra sobre 19.834 notas, y la tool no se usa para
enumerar. Separar los schemas evita que el mismo campo signifique dos cosas.

El conteo es una segunda consulta con los mismos filtros (`contar_por_filtros`). Se descartó
`count(*) OVER ()` en la misma consulta: devuelve vacío cuando el `offset` se pasa del final, justo
el caso en que el agente necesita saber el total. En producción la consulta de 2022 tarda 2 ms
(bitmap scan sobre `idx_fecha`).

El orden pasa a `fecha DESC, id DESC`. Sin desempate, Postgres puede devolver en distinto orden las
notas del mismo día entre una página y la siguiente, y el agente vería repetidos o perdería notas.

### D4. `limit` 1–200, default 50

200 cubre el año con más femicidios por nota (2025: 244) en dos llamadas y el resto en una. El
default queda en 50 para no cambiar el comportamiento de quien no lo pase. La descripción le pide
`limit=200` al enumerar.

### D5. Snippet de 200 caracteres en `listar_por_filtros`

Con 500 caracteres los 118 resultados de 2022 pesan ~98 KB; con 200, ~63 KB (estimado en
producción sobre título + snippet + URL + campos). El arranque de una nota policial ya trae
víctima, lugar y hecho. `buscar_noticias` mantiene 500 porque devuelve pocas notas y sirve para
responder sobre un caso puntual.

### D6. `top_k` por llamada en `Retriever.retrieve`

La tool hacía `state.retriever._top_k = top_k` y lo restauraba en un `finally`. El Retriever es un
singleton y `retrieve` corre en un thread (`asyncio.to_thread`): dos llamadas concurrentes con
distinto `top_k` se pisaban. Se pasa como argumento; el del constructor queda como default.

### D7. Descripciones de las tools

FastMCP publica el docstring de cada función como `description`. Cada una dice para qué sirve la
tool y, sobre todo, para qué **no** sirve:

- `buscar_noticias`: caso puntual o tema; no enumera un período, para eso `listar_por_filtros`.
  Define los tres `tipo_caso` y cómo leer `requiere_revision`.
- `listar_por_filtros`: la receta completa para "femicidios de 2022" (`tipo_caso`, fechas,
  `limit=200`), cómo leer `total`/`hay_mas`/`offset`, que `departamento` falta en la mayoría de
  las notas, y "son notas, no casos": agrupar por víctima y fecha, no convertir `total` en conteo.
- `estadisticas`: cuenta notas, no casos; no responde "cuántos femicidios hubo".

Los tests (`tests/mcp_server/test_descripciones.py`) fijan las frases que sostienen la decisión
B1 ("notas, no casos") y la derivación a `listar_por_filtros`, para que un cambio futuro no las
borre sin darse cuenta.

## Lado del chatbot (propuesta aparte, no aplicada)

Vive en `siempre-vivas/chatbot` y no se toca en este change. La skill
`my_agent/skills/fuentes-femiscraper/SKILL.md` contradice hoy la decisión B1 y no conoce los
filtros nuevos:

1. **Sacar de "Cuándo activar"** "Estadísticas agregadas…" y "Evolución temporal (cantidad de casos
   por mes/año)". Reemplazar por: "Listado de casos de un período o lugar".
2. **Actualizar la tabla de tools** con `tipo_caso` en `buscar_noticias` y `listar_por_filtros`, y
   `offset` en `listar_por_filtros`.
3. **Cambiar las queries útiles:**
   - "¿qué femicidios hubo en 2022?" →
     `femiscraper_listar_por_filtros(tipo_caso=["femicidio"], fecha_desde="2022-01-01", fecha_hasta="2022-12-31", limit=200)`;
     si `hay_mas`, una segunda llamada con `offset`.
   - "noticias sobre femicidio en Jujuy" → hoy sugiere `buscar_texto("femicidio")`, que trae
     notas al azar; pasar a `listar_por_filtros(tipo_caso=["femicidio"], limit=20)`.
   - "casos en el departamento Tilcara" → aclarar que `departamento` falta en muchas notas.
4. **Agregar a "Limitaciones":** las tools devuelven notas, no casos; responder con la lista de
   casos (víctima, fecha, lugar, fuentes) y nunca con un número de femicidios. Las notas con
   `requiere_revision: true` se presentan como "posible femicidio, en revisión".
5. **Quitar** "El corpus puede estar mayormente etiquetado como `sin_clasificar`": ya no es cierto
   (las 2.398 relevantes están clasificadas).

El cambio del MCP funciona sin esto (las descripciones de las tools ya guían al modelo), pero la
skill y las descripciones no deberían decir cosas opuestas.

## Riesgos

- **El modelo ignora la descripción y sigue partiendo por meses.** Se mide con h2 después del
  deploy; si pasa, el punto 3 de la propuesta del chatbot es la palanca siguiente.
- **Respuestas largas.** Dos páginas de 200 notas son ~100 KB de contexto. Aceptable para DeepSeek
  V4 Flash; el panel de fuentes del chatbot ya filtra a las citadas.
- **`total` cambia de significado** para cualquier consumidor que lo leyera como "devueltas". El
  único consumidor es el chatbot y lee `docs`.

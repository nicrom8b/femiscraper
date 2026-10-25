# Tasks — exponer-tipo-caso-mcp

## 1. Filtro por tipo_caso en la capa RAG

- [x] 1.1 Tests en `tests/rag/test_filters.py`: `RAGFilters(tipo_caso=[...])` valida contra `femicidio`, `tentativa`, `contexto` (`no_aplica` → `ValueError` "tipos de caso invalidos") y `to_repo_dict()` lo incluye
- [x] 1.2 `TIPOS_CASO_VALIDOS` y `validar_tipo_caso()` en `femiscraper/rag/filters.py`; campo `tipo_caso` en `RAGFilters`
- [x] 1.3 Tests en `tests/rag/test_retriever.py`: `retrieve(..., top_k=12)` usa 12 sin cambiar el default; fuera de [1, 100] → `ValueError`
- [x] 1.4 `Retriever.retrieve` recibe `top_k` por llamada; `validar_top_k()` compartido con el constructor

## 2. Repositorio

- [x] 2.1 Tests en `tests/storage/test_repository_tipo_caso_mcp.py` (Postgres real): filtro por tipo; incluye abstenciones en revisión y excluye las sin capa 2 y las `no_aplica`; sin filtro no cambia nada; `contar_por_filtros` ignora `limit`; `offset` pagina sin repetir ni perder con fechas iguales; `buscar_por_similitud` filtra por `tipo_caso`
- [x] 2.2 `listar_por_filtros` con `tipo_caso`, `offset` y orden `fecha DESC, id DESC`; `contar_por_filtros` con los mismos filtros; helpers `_condicion_tipo_caso` y `_aplicar_filtros_listado`
- [x] 2.3 `buscar_por_similitud` aplica `filtros["tipo_caso"]`

## 3. Tools del MCP

- [x] 3.1 Tests: `buscar_noticias` propaga `tipo_caso`, lo valida, valida `top_k` y no muta el Retriever; los docs exponen `tipo_caso` y `requiere_revision` (NULL → `false`)
- [x] 3.2 Tests: `listar_por_filtros` devuelve `total` real, `n_resultados`, `offset`, `hay_mas`; pasa `tipo_caso`/`offset` al listado y los mismos filtros (sin paginación) al conteo; snippet de 200; `tipo_caso`, `limit` u `offset` inválidos → `ToolError`
- [x] 3.3 Test: `consultar_caso` expone `tipo_caso` y `requiere_revision`
- [x] 3.4 `NoticiaSnippet` con `tipo_caso` y `requiere_revision`; `ListaPaginadaResult`
- [x] 3.5 `server.py`: filtro, paginación, `SNIPPET_LISTADO = 200`, `MAX_LIMIT_LISTADO = 200`, `top_k` por llamada
- [x] 3.6 Tests en `tests/mcp_server/test_descripciones.py`: las cinco tools tienen descripción; `listar_por_filtros` menciona `tipo_caso`, `hay_mas` y "notas, no casos"; `buscar_noticias` deriva a `listar_por_filtros`; `estadisticas` advierte que cuenta notas
- [x] 3.7 Docstrings de las cinco tools

## 4. Verificación local

- [x] 4.1 `uv run pytest -m "not slow"` verde (439 passed) y `uv run ruff check femiscraper/ tests/` limpio
- [x] 4.2 Plan de la consulta de 2022 en producción (solo lectura): 118 filas, 2 ms; payload estimado ~63 KB

## 5. Deploy (requiere OK de Jorge: excepción al congelamiento hasta el 13/11)

- [ ] 5.1 En mordor: `git pull` de la rama, `docker compose build femiscraper-mcp` y recrear el contenedor
- [ ] 5.2 **Reiniciar `chatbot-api-1`** (si no, "Session not found") y correr `chatbot/e2e/smoke.mjs`
- [ ] 5.3 `docker builder prune -f` (disco / al 76 %)
- [ ] 5.4 Verificar con un cliente MCP que `listar_por_filtros` publica `tipo_caso`/`offset` y la descripción nueva

## 6. Medición

- [ ] 6.1 Re-correr `scripts/evaluar_generacion_chatbot.py` con h1–h4 (`preguntas_historico.json`) y comparar con el "antes" del 2026-10-25 (h2: 62 s, 677 fuentes, ~13 rondas, respuesta con conteo)
- [ ] 6.2 Re-correr P06 y P07 de la evaluación del 2026-10-12
- [ ] 6.3 Registrar el antes/después en `docs/` y en esta propuesta

## 7. Cierre

- [ ] 7.1 Proponer en `siempre-vivas/chatbot` la actualización de la skill `fuentes-femiscraper` (ver `design.md`)
- [ ] 7.2 Actualizar las tablas de tools de `README.md` y `ARCHITECTURE.md` (describen lo desplegado: se cambian después del deploy)
- [ ] 7.3 Archivar el change y sincronizar el spec `mcp-server` a `openspec/specs/` (hoy solo existe en el archivo de `add-mcp-server`)

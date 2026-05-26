# F6 — Servidor MCP (diseño)

**Fecha**: 2026-05-26
**Autor**: Jorge Justino Riera
**Estado**: Design — esperando aprobación para pasar a writing-plans
**Reemplaza**: el plan tentativo en `01 - Projects/Fases TF/F6 - Servidor MCP.md` (que asumía SDK MCP plano con stdio y `Stats` sin definir)
**Cambio openspec asociado**: `openspec/changes/add-mcp-server/`

---

## 1. Resumen

F6 implementa la **interfaz MCP estandarizada** del TF: un servidor FastMCP sobre HTTP Streamable que expone 5 tools que un agente cliente (Claude Desktop, Claude Code, scripts) puede invocar para hacer retrieval semántico, fetch por ID, agregados estadísticos, listado por filtros estructurados y búsqueda lexical sobre el corpus.

F6 es deliberadamente una **capa fina** sobre F5: las tools son adapters que parsean argumentos, llaman al `Retriever` (F5) o a `NoticiaRepository`, y mapean el resultado a Pydantic models. Cero lógica nueva de retrieval, cero síntesis en prosa — el agente cliente sintetiza.

Esta decisión alinea con la filosofía MCP ("tools devuelven datos, agentes sintetizan") y se beneficia de toda la inversión hecha en F5: el contrato `Retriever.retrieve` es estable, los filtros (`RAGFilters`) ya validan invariantes, y el embedder corre como singleton para evitar la latencia de carga del modelo.

---

## 2. Decisiones de diseño

| Decisión | Opción elegida | Razón |
|---|---|---|
| Framework MCP | **FastMCP (en `mcp[cli]`)** | Decoradores `@mcp.tool()`, schemas inferidos de type hints, lifespan management, in-process Client para tests. |
| Transport | **HTTP Streamable** | Servicio HTTP real demostrable remotamente. FastMCP hace el switch trivial; el costo es marginal vs stdio. |
| Alcance | **5 tools** | `buscar_noticias`, `consultar_caso`, `estadisticas`, `listar_por_filtros`, `buscar_texto`. Cubre semántico + estructurado + lexical. |
| Arquitectura | **Thin wrapper sobre F5** | Las tools son adapters; no se duplica lógica de retrieval ni se enriquece el output con prosa. |
| Lifecycle del embedder | **Singleton en `lifespan`** | El embedder ocupa ~400 MB y tarda ~10s en cargar. Cargar por request es inviable. |
| Concurrencia | **`asyncio.to_thread(retriever.retrieve, ...)`** | `embedder.embed_query` es sync (PyTorch); wrapeamos para no bloquear el event loop. |
| DB sessions | **Una `SessionLocal()` por request** | Patrón estándar SQLAlchemy; evita conexiones colgadas. |
| Schemas | **Jerarquía Pydantic** | `NoticiaSnippet` → `NoticiaSnippetRanked` / `NoticiaCompleta`. Todas incluyen `url` y `fuente` para citation. |
| `estadisticas` | **Agregados básicos** | total + por_clasificacion + por_fuente + por_departamento. Datos crudos; el agente sintetiza. |
| Lógica de DB | **En `NoticiaRepository`, no en las tools** | Consistencia con el resto del proyecto; testeable independiente del transport. |
| Healthcheck | **Endpoint `GET /health` separado de `/mcp/`** | Para `docker-compose healthcheck` y verificación externa. |
| Manejo de errores | **`ToolError` de FastMCP** | JSON-RPC errors estructurados con mensajes legibles; excepciones inesperadas se traducen a "error interno" sin leakear detalles. |
| CLI | **Subcomando `mcp-serve`** | Coherencia con `scrape`, `embed`, `search`. |
| Deployment | **Nuevo servicio en `docker-compose.yml`** | Comparte la DB de Postgres existente; demo end-to-end con `docker compose up`. |
| Autenticación | **Ninguna** (MVP) | Demo académico local. Documentado en README como riesgo conocido. |
| MCP Resources / Prompts | **Fuera de scope** | Mencionados como "extensión futura" en el informe; F6 cubre las Tools, que son la primitiva relevante para el RAG. |

---

## 3. Arquitectura del módulo

```
femiscraper/mcp_server/
├── __init__.py
├── server.py            # FastMCP app + lifespan + 5 @mcp.tool() + custom /health route
├── schemas.py           # Pydantic response models
└── deps.py              # build_retriever() factory + get_session_factory()

tests/mcp_server/
├── __init__.py
├── conftest.py          # fixtures: mcp_client (in-process), FakeEmbedder, db_session
├── test_schemas.py
├── test_lifespan.py
├── test_buscar_noticias.py
├── test_consultar_caso.py
├── test_estadisticas.py
├── test_listar_por_filtros.py
└── test_buscar_texto.py
```

Diagrama de capas:

```
[Cliente MCP: Claude Desktop / Claude Code / curl]
          ↓ HTTP Streamable (POST /mcp/)
   [FastMCP server — uvicorn]
          ↓
   [Retriever (F5)]  ──→ embedder.embed_query → buscar_por_similitud (HNSW)
   [NoticiaRepository (F2 extendido)]  ──→ SQL: obtener_por_id, agregados, listar_por_filtros, buscar_texto
          ↓
   [PostgreSQL 16 + pgvector]
```

---

## 4. Tools expuestas

| Tool | Signature | Wrap de |
|---|---|---|
| `buscar_noticias` | `(query, top_k=5, clasificacion?, fuente?, fecha_desde?, fecha_hasta?) → BusquedaResult` | `Retriever.retrieve` |
| `consultar_caso` | `(id: int) → NoticiaCompleta` | `NoticiaRepository.obtener_por_id` |
| `estadisticas` | `(fecha_desde?, fecha_hasta?) → EstadisticasOut` | `NoticiaRepository.agregados` |
| `listar_por_filtros` | `(fuente?, departamento?, fecha_desde?, fecha_hasta?, clasificacion?, limit=50) → ListaResult` | `NoticiaRepository.listar_por_filtros` |
| `buscar_texto` | `(termino, limit=20) → ListaResult` | `NoticiaRepository.buscar_texto` |

Todas las respuestas garantizan `url` y `fuente` en cada doc para citation.

---

## 5. Cambios al repo

### Código nuevo
- `femiscraper/mcp_server/` (4 archivos, ~250 líneas)
- `tests/mcp_server/` (8 archivos, ~300 líneas, ~25 tests)
- `docs/mcp-client-config.md` (config Claude Desktop + demo transcript)
- `femiscraper/mcp_server/README.md` (quickstart)

### Código modificado
- `femiscraper/main.py`: subcomando `mcp-serve` con `--host --port --model`
- `femiscraper/storage/repository.py`: 3 métodos nuevos (`obtener_por_id`, `agregados`, `listar_por_filtros`) + 1 extendido (`buscar_texto` acepta `limit`)
- `femiscraper/config.py`: 3 settings (`MCP_HOST`, `MCP_PORT`, `MCP_PATH`)
- `pyproject.toml`: deps `mcp[cli]`, `uvicorn`
- `docker-compose.yml`: servicio `femiscraper-mcp`
- `ARCHITECTURE.md`: sección "MCP Server"; corrección de "No es un servicio HTTP"

### Sin migraciones Alembic
Este change no toca el schema. Toda la query nueva opera contra columnas existentes.

---

## 6. Riesgos

- **HTTP sin auth bind a 0.0.0.0**: cualquiera en la red puede invocar las tools. Documentado en README; aceptable para demo local. Mitigación recomendada para uso fuera de demo: bind a `127.0.0.1` o reverse-proxy con auth.
- **Carga del embedder al arrancar (~10s)**: `/health` devuelve 503 durante ese tiempo. `docker-compose healthcheck` necesita `start_period: 30s`.
- **`asyncio.to_thread` no es preemptable**: requests largas ocupan un thread del pool por su duración. Para demo single-user no es problema. Para escala mayor: `--limit-concurrency` o workers múltiples.
- **FastMCP API puede cambiar**: SDK nuevo (2024–2025). Pin a versión concreta en `pyproject.toml`.
- **Healthcheck no verifica DB**: decisión consciente para no multiplicar load de Postgres con el polling del healthcheck. Errores de DB se manifestarán por request, no en `/health`.

---

## 7. Estimación de horas (encaja en 25h del cronograma F6)

| Bloque | Horas |
|---|---|
| Setup deps + skeleton FastMCP + lifespan | 2 |
| Schemas Pydantic + tests | 1 |
| 3 métodos nuevos en repo + tests | 3 |
| Tool `buscar_noticias` + tests | 2 |
| Tool `consultar_caso` + tests | 1 |
| Tool `estadisticas` + tests | 2 |
| Tool `listar_por_filtros` + tests | 2 |
| Tool `buscar_texto` + tests | 1 |
| Healthcheck + lifespan + error handling robusto | 2 |
| CLI `mcp-serve` + tests | 1 |
| Docker compose service + smoke test E2E | 2 |
| Documentación (Architecture, README, demo) | 3 |
| Buffer (bugs, demo con dirección) | 3 |
| **Total** | **25** |

---

## 8. Criterios de "hecho" (Definition of Done)

- [ ] 5 tools implementadas en `femiscraper/mcp_server/`
- [ ] 3 métodos nuevos + 1 extendido en `NoticiaRepository`
- [ ] Subcomando CLI `mcp-serve`
- [ ] Tests por tool con happy path + ≥3 error cases (~25 tests)
- [ ] `docker compose up femiscraper-mcp` levanta el server y responde a `/health`
- [ ] Configuración Claude Desktop + 1 transcript de demo en `docs/mcp-client-config.md`
- [ ] `ARCHITECTURE.md` actualizado
- [ ] Change openspec archivable a `openspec/specs/mcp-server/`

---

## 9. Fuera de alcance (explícito para el informe)

- Autenticación / rate limiting
- MCP Resources y Prompts (mencionar como "extensión futura")
- Multi-turn / memoria conversacional (la maneja el cliente)
- Re-ranking, cross-encoder, LLM local (F5 ya declaró retrieval-only)
- Auto-detección de filtros desde el query en lenguaje natural
- Streaming token-by-token de tool responses (los tool results son JSON completos; el "streaming" del transport es del protocolo)

# Documentación de femiscraper

Índice de `docs/`. Para la visión de conjunto, empezar por [`../ARCHITECTURE.md`](../ARCHITECTURE.md);
para instalar y correr, [`../README.md`](../README.md).

## Resultados de evaluación

| Documento | Contenido |
|---|---|
| [clasificador-resultados-f3b.md](clasificador-resultados-f3b.md) | Clasificador ternario original (femicidio / tentativa / irrelevante): F1 macro 0,653, no alcanza el criterio de 0,80. Motiva el esquema de dos capas |
| [calibracion-umbral.md](calibracion-umbral.md) | Capa 1 binaria: AUC-PR, barrido de umbral y CV anidada; F1(`relevante`) 0,806 ± 0,103 con umbral 0,45 |
| [subclasificador-tipo-caso.md](subclasificador-tipo-caso.md) | Capa 2 con ML estadístico sobre 73 notas: resultado negativo pre-registrado (precisión `femicidio` 0,683) |
| [capa2-llm.md](capa2-llm.md) | Capa 2 con DeepSeek V4 Flash y V4.1 Flash: evaluación contra las 73 doradas (v1 a v7; F1 macro 0,928 con la v5 y 0,927–0,928 con la v7, vigente), corrida de producción del 2026-08-30 y tasa de rechazo |
| [eval_capa2_v7_2026-11-22_run1.json](eval_capa2_v7_2026-11-22_run1.json) / [run2](eval_capa2_v7_2026-11-22_run2.json) | Resultados crudos de las dos corridas del prompt v7 contra las 73 doradas |
| [eval_embedders.md](eval_embedders.md) | Comparación de 3 modelos de embeddings abiertos; cierre de F4 (se mantiene multilingual-e5-base) |
| [eval_retrieval.md](eval_retrieval.md) | Evaluación del retrieval (F5): diseño Cranfield, pooling, métricas, e5 vs BM25 vs híbrido RRF, significancia por bootstrap; § 10: indexado de la nota completa (2026-11-14) |
| [eval_retrieval_resultados_2026-10-12.json](eval_retrieval_resultados_2026-10-12.json) | Resultados crudos de `scripts/evaluar_retrieval.py` (rankings y métricas por consulta) |
| [eval_retrieval_resultados_2026-11-14.json](eval_retrieval_resultados_2026-11-14.json) | Resultados crudos del indexado de la nota completa en fragmentos, incluido el índice desplegado (`eval_retrieval.md` § 10) |
| [eval_contexto_largo_2026-11-14.json](eval_contexto_largo_2026-11-14.json) | Exploración previa: truncado, título, fragmentos y `bge-m3` de contexto largo (`eval_retrieval.md` § 10.5) |
| [eval-mcp-tipo-caso-2026-10-25.md](eval-mcp-tipo-caso-2026-10-25.md) | Chatbot antes/después de `exponer-tipo-caso-mcp`: "femicidios de 2022" baja de 62 s y ~13 rondas a 19 s y 2 rondas; crudos en [eval_historico_antes_2026-10-25.json](eval_historico_antes_2026-10-25.json), [eval_historico_despues_2026-10-25.json](eval_historico_despues_2026-10-25.json) y [eval_p06_p07_despues_2026-10-25.json](eval_p06_p07_despues_2026-10-25.json) |
| [eval_candidatos_bm25.md](eval_candidatos_bm25.md) | Candidatos BM25 por consulta (2026-05-25), insumo de la anotación inicial del eval set |

## Decisiones de arquitectura (ADR)

| Documento | Contenido |
|---|---|
| [adr/0001-monolito-modular.md](adr/0001-monolito-modular.md) | Monolito modular con imágenes `batch` / `serve`; scheduler con `crond` en compose; criterios para extraer microservicios. Aceptada |
| [adr/0002-capa1-modelos-de-decision.md](adr/0002-capa1-modelos-de-decision.md) | Jev y Laya como alternativa a TF-IDF + LR en la capa 1. Diferida |
| [adr/0003-busqueda-hibrida.md](adr/0003-busqueda-hibrida.md) | Búsqueda híbrida e5 + BM25 (RRF). Diferida |

## Operación e incidentes

| Documento | Contenido |
|---|---|
| [postmortem-scheduler-crond.md](postmortem-scheduler-crond.md) | La ingesta programada no corrió del 2026-08-08 al 2026-09-06 (crontab no-root en BusyBox) y tres defectos latentes encontrados en la misma auditoría |
| [postmortem-capa2-opencode-go.md](postmortem-capa2-opencode-go.md) | Capa 2 caída ~36 h por un cambio de contrato de OpenCode Go (2026-09-07/08), `tenacity` faltante y disco lleno |

## Integración MCP

| Documento | Contenido |
|---|---|
| [mcp-chatbot-sv-conexion.md](mcp-chatbot-sv-conexion.md) | Conexión con el chatbot Siempre Vivas: red Docker, URL, handshake, troubleshooting |
| [mcp-client-config.md](mcp-client-config.md) | Configuración de clientes genéricos (Claude Desktop, Claude Code, OpenCode). Ojo: usa `/mcp/` con barra final; el path canónico es `/mcp` |
| [demo-transcript-opencode.md](demo-transcript-opencode.md) | Transcript de una sesión real de OpenCode usando las tools (2026-07-26) |

## Protocolos y relevamientos

| Documento | Contenido |
|---|---|
| [protocolo-etiquetado-binario.md](protocolo-etiquetado-binario.md) | Protocolo de etiquetado de relevancia temática y esquema de dos capas (2026-07-10) |
| [validacion-fuentes-2026-04-19.md](validacion-fuentes-2026-04-19.md) | Validación inicial de los 10 medios: HTTP, selectores, recomendación por medio |
| [sondeo-historico-2026-05-16.md](sondeo-historico-2026-05-16.md) | Arreglos de scrapers y cobertura desde 2026-01-01 |
| [sondeo-historico-2020-2026-05-17.md](sondeo-historico-2020-2026-05-17.md) | Factibilidad de extender la cobertura a 2020 por medio + resultado real del backfill a 2021 (2026-10-21) |

## Diseños y planes de implementación

| Documento | Contenido |
|---|---|
| [superpowers/specs/2026-05-25-f5-retrieval-eval-design.md](superpowers/specs/2026-05-25-f5-retrieval-eval-design.md) | Diseño de F5: retrieval sin generación en el sistema, evaluación con métricas IR |
| [superpowers/specs/2026-05-26-f6-mcp-server-design.md](superpowers/specs/2026-05-26-f6-mcp-server-design.md) | Diseño de F6: servidor FastMCP con 5 tools |
| [superpowers/plans/2026-05-25-f5-retrieval-eval.md](superpowers/plans/2026-05-25-f5-retrieval-eval.md) | Plan de implementación de F5 (histórico: preveía 5 embedders y un notebook, luego reemplazado por `scripts/evaluar_retrieval.py`) |

## Fuera de `docs/`

- `data/prompt_ufem.md` — prompt versionado de la capa 2.
- `data/rag_eval_set.yaml` — 26 consultas de evaluación de retrieval con juicios de relevancia.
- `data/eval_generacion.json` — 13 preguntas para evaluar la generación del chatbot.
- `openspec/specs/` y `openspec/changes/` — especificaciones y cambios.

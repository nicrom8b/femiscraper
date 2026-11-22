# Change: Sub-clasificación y extracción UFEM con LLM (`tipo_caso` + campos) — capa 2 vía DeepSeek V4 Flash

## Why

La capa 2 (`tipo_caso`: femicidio/tentativa/contexto) no alcanzó el piso de precisión ≥ 0.90 por clase con el modelo estadístico (TF-IDF + LogReg): 0.683 en `femicidio` con cobertura 49% (resultado negativo documentado en `docs/subclasificador-tipo-caso.md`). La causa raíz es la escasez de datos (21–24 ejemplos por clase, piso ~40), no el algoritmo.

Un LLM aporta el conocimiento del dominio sin entrenarse, y el proyecto ya opera uno en producción: **DeepSeek V4 Flash vía OpenCode Go** en el sv-chatbot (Strands Agents + LiteLLM, `openai/deepseek-v4-flash`, base `opencode.ai/zen/go/v1`, ADR-001 del vault). Reusar ese mismo modelo permite **clasificar + extraer en una sola pasada**: decide `tipo_caso` y, si es `femicidio`/`tentativa`, extrae los campos UFEM (víctima, agresor, vínculo, modalidad, lugar, estado judicial, flags interseccionales) — desbloqueando F3c que estaba bloqueado.

## What Changes

- **Módulo `femiscraper/llm/extractor.py`** (`ExtractorLLM`): una llamada por noticia relevante → JSON estructurado con `tipo_caso` + campos UFEM. Abstención explícita (`confianza < umbral` → `requiere_revision=True`) para conservar la cola manual.
- **Settings**: `LLM_MODEL=openai/deepseek-v4-flash`, `LLM_BASE_URL=https://opencode.ai/zen/go/v1`, `OPENCODE_GO_API_KEY` (desde `.env`, nunca commiteada).
- **Dependencia**: `litellm` como extra `[llm]`.
- **Evaluación contra las 73 etiquetas doradas**: las 73 dejan de ser train set y pasan a **eval set** del LLM — precisión por clase (con abstención), cobertura, y P/R de los campos UFEM sobre una muestra.
- **Descripción del esquema UFEM** en el prompt (taxonomía del Protocolo UFEM 2018 + F1), versionado (data): salida JSON validada por Pydantic.
- **CLI `extraer`**: lote sobre `clasificacion='relevante'`, `--dry-run`, `--limit`, `--model`, `--umbral`.
- **Persistencia**: escribe `tipo_caso`, `score_tipo_caso`, `victimas`, `agresores`, `lugares`, `vinculo`, `modalidad`, `lugar_tipo`, `departamento`, `municipio`, `denuncias_previas`, `estado_judicial`, flags interseccionales — respetando la invariante `tipo_caso IS NOT NULL ⟹ clasificacion='relevante'` y sin sobrescribir las 73 anotaciones manuales salvo flag explícito.

## Capabilities

### New Capabilities

- `llm-extraction`: sub-clasificación de `tipo_caso` y extracción de campos UFEM vía LLM (DeepSeek V4 Flash / OpenCode Go), con abstención por confianza y dominio restringido a relevantes.

### Modified Capabilities

- `cli`: agrega subcomando `extraer`.
- `storage`: nuevos setters para escribir campos UFEM (JSONB víctimas/agresores/lugares + columnas UFEM próximas).

## Impact

- **Nuevo**: `femiscraper/llm/__init__.py`, `femiscraper/llm/extractor.py`, `femiscraper/llm/schemas.py` (Pydantic), `tests/llm/`, `data/prompt_ufem.md` (prompt versionado), `docs/capa2-llm.md` (resultados de evaluación).
- **Modificado**: `femiscraper/config.py` (settings LLM), `pyproject.toml` (extra `[llm]`), `femiscraper/main.py` (subcomando `extraer`), `femiscraper/storage/repository.py`, `CLAUDE.md`, `ARCHITECTURE.md`.
- **Migración Alembic**: ninguna (todas las columnas ya existen desde 0004/0005).
- **Dependencias**: `litellm` (extra opcional), ninguna otra.
- **Alcance de datos**: ~689 noticias `relevante` (73 ya anotadas a mano se evalúan, no se reescriben por default).

## Non-Goals

- **Cambiar la capa 1** (clasificador binario + umbral 0.45 + filtro de indexación F4): intactos.
- **Entrenar/fine-tunear** el modelo: el LLM se usa frozen, la reproducibilidad se garantiza por temperatura baja + prompt versionado + eval contra etiquetas doradas.
- **Sustituir `femicidios_confirmados()`**: su semántica (`tipo_caso IN ('femicidio','tentativa')`) no cambia; crece la cobertura.
- **Costo**: la extracción corre en la subscription OpenCode Go existente; no se agrega ningún proveedor nuevo.
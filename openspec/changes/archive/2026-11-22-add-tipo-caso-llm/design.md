# Design — add-tipo-caso-llm

## Contexto

Ver proposal.md — la capa 2 ML (TF-IDF + LogReg) no alcanzó el piso de precisión (resultado negativo en `docs/subclasificador-tipo-caso.md`), por escasez de datos. Este design pivota la capa 2 a **LLM** reutilizando el modelo en producción del sv-chatbot.

Hechos verificados en el repo `chatbot` y el vault:
- Chip: `openai/deepseek-v4-flash` vía LiteLLM, base `https://opencode.ai/zen/go/v1`, key `OPENCODE_GO_API_KEY` en `.env` (ADR-001 vault, estado aceptada 2026-08-18).
- La key vive en `chatbot/.env` (NO se commitea); el `.env` de femiscraper tendrá su propia copia.

## Goals / Non-Goals

**Goals**
- Sub-clasificar `tipo_caso` y extraer campos UFEM con 1 llamada LLM por noticia.
- Evaluar contra las 73 etiquetas doradas con la misma métrica de la capa 2 (precisión por clase sobre no-abstenidas + cobertura).
- Reutilizar la infra LLM existente (LiteLLM + OpenCode Go), no agregar proveedores.

**Non-Goals**
- Fine-tuning del modelo (frozen, temperatura baja + prompt versionado).
- Cambiar la capa 1.
- Sustituir la semántica de `femicidios_confirmados()`.
- Correr la extracción sobre `irrelevante`.

## Decisions

### D1 — Reusar LiteLLM + DeepSeek V4 Flash vía OpenCode Go

La infraestructura ya está probada en el chatbot de producción. Por qué no alternativas:
- **sklearn/ML de nuevo**: ya falló por n=73 (resultado negativo). Descartado.
- **Ollama local**: eval previa (ADR-001 D2) lo dejó como opción local, pero el proyecto adoptó OpenCode Go como LLM principal de Siempre Vivas; mantiene coherencia institucional y una sola key.
- **OpenAI directo**: `openai` ya es dependencia (extra eval), pero agrega un proveedor y costo nuevo al proyecto institucional que ya paga OpenCode Go.

Implementación: `litellm` como extra `[llm]` + `LiteLLMClient` fino (temperature 0.1, max_tokens 4096) en `femiscraper/llm/`. Mismo patrón que `my_agent/agent.py:37`.

### D2 — Una pasada: clasificar + extraer en el mismo prompt

El prompt pide un JSON único: `tipo_caso`, `confianza`, `requiere_revision`, y campos UFEM condicionales (solo si `tipo_caso != 'contexto'`). Razones:
- **Costo/latencia**: 1 llamada por noticia, no 2.
- **Coherencia**: el mismo modelo que decide que es un femicidio es el que lee víctima/agresor; evita el caso "clasifica femicidio pero la extracción no encuentra nada porque parte de otro texto".
- **Evaluación bicéfala**: las 73 anotadas permiten medir `tipo_caso`; los campos UFEM se miden sobre una muestra leyendo la noticia.

Alternativa descartada: dos llamadas (clasificar, y si no-contexto, extraer). Más control, pero doble costo/latencia sin ganancia de calidad demostrable.

### D3 — Abstención explícita, no probabilística

A diferencia del modelo estadístico (que tenía `predict_proba`), el LLM expone su propia señal: el campo `confianza` en el JSON. Regla:
- `confianza >= umbral` → escribe `tipo_caso` + `score_tipo_caso=confianza`.
- `confianza < umbral` → `requiere_revision=True`, `tipo_caso=NULL`, `score_tipo_caso=confianza`.

Razón: tras la calibración fallida de la capa 2 ML, la abstención sigue siendo la salvaguarda de la cifra central del informe; el LLM debe poder decir "no estoy seguro" sin forzar etiqueta.

### D4 — Evaluación honesta contra etiquetas doradas

Las 73 manuales son **eval set**, no train. Métrica idéntica a la capa 2 ML para comparar:
- Cobertura, precisión por clase sobre no-abstenidas, F1 macro (reusando el esquema de `evaluacion_tipo_caso.py` pero mapeando las predicciones del LLM).
- UFEM: P/R de víctima y agresor contra una muestra leída manualmente (documentar número de casos evaluados).

Reproducibilidad: `temperature=0.1`, prompt versionado en `data/prompt_ufem.md`, fecha + modelo registrados en la corrida.

### D5 — Persistencia sin migración

Todas las columnas ya existen (migraciones 0001/0004/0005). Se agrega `llm_model` y `llm_fecha_extraccion` al modelo ORM — si faltan, micro-migración `0006` aditiva (nullable). Reutiliza `actualizar_entidades` + `actualizar_contexto_ufem` y agrega `persistir_extraccion(resultado, force)` que respeta `tipo_caso IS NOT NULL ⟹ relevante`.

### D6 — Costo

~689 noticias relevantes × 1 llamada ≈ texto promedio ~1.5–2k tokens/noticia. A la tarifa de DeepSeek V4 Flash esto es trivial dentro de la subscription OpenCode Go. En `--dry-run`/`--limit` para control; log de tokens consumidos por corrida.

### D7 — La capa 2 entra al orquestador `ingest` como stage final

`ingest` pasa a `scrape → classify → embed → extraer` (`main.py`). Razones:
- **Cierre del proceso**: la ingesta automática (2×/día) procesa las noticias nuevas; con `extraer` como stage, las relevantes nuevas quedan sub-clasificadas y enriquecidas sin intervención manual.
- **Solo sobre lo nuevo**: `extraer_pendientes(..., solo_sin_tipo_caso=True)` toma solo las relevantes sin `tipo_caso` (el volumen diario es chico, ~10-30 noticias → costo/tokens acotado).
- **Degradación graceful**: si falta `OPENCODE_GO_API_KEY`, el stage reporta `skipped_sin_key` y la ingesta termina `ok` — el RAG no depende de `tipo_caso`, por lo que una falla de la capa 2 no debe bloquear el pipeline.

Alternativa descartada: dejar `extraer` fuera del orquestador (solo a demanda). Mantuvo el pipeline liviano pero dejaba el enriquecimiento dependiente de intervención manual — el usuario decidió integrarlo.

## Riesgos / Trade-offs

| Riesgo | Mitigación |
|---|---|
| LLM "alucina" nombres de víctima/agresor | Validación Pydantic + exigir que el nombre surja del texto + revisión humana de la muestra (F3c manual sigue como fallback) |
| Salida LLM varía entre corridas | temperature 0.1 (casi determinista; incompatible con temperature 0 en el proveedor) + prompt versionado + fecha/modelo registrados |
| `OPENCODE_GO_API_KEY` expuesta | Solo `.env` (gitignored); `settings` la lee con `SecretStr`; `docs/` documenta cómo configurarla sin valores |
| El LLM copia la abstención (requiere_revision siempre) | Umbral calibrado en la evaluación contra las 73 + prompt que instruye a marcar confianza alta cuando el caso es claro |
| Costo si se corre sobre todo el corpus de golpe | `--limit` por defecto (ej. 200) + `--dry-run`; la corrida completa es bajo demanda |
| `litellm` versión incompatible | Extra opcional `[llm]`, los tests de lint no dependen de él; los tests de integración se marcan `@pytest.mark.slow` |

## Migration Plan

1. Agregar settings LLM + extra `[llm]` → `uv sync`.
2. `ExtractorLLM` + schema Pydantic + prompt versionado → eval contra las 73 (`--dry-run` con `--limit`).
3. Micro-migración `0006_llm_fields` si `llm_model`/`llm_fecha_extraccion` no existen.
4. CLI `extraer` + persistencia → corrida de producción bajo demanda.
5. Documentar resultados en `docs/capa2-llm.md` y vault.

Rollback: `DELETE WHERE score_tipo_caso IS NOT NULL AND llm_model IS NOT NULL` revierte lo automático sin tocar las 73 manuales (spec Reversibilidad).

## Open Questions

- ¿La extracción UFEM cubre también `contexto` (marchas/leyes no tienen víctima) o solo `femicidio`/`tentativa`? → Por ahora solo las dos primeras (spec ya lo condiciona); evaluable tras la primera corrida.
- ¿Queda la extracción LLM como feature "permanente" del TF o como herramienta post-defensa? → Decisión de alcance; no cambia el diseño.
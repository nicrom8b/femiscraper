# Tasks — add-tipo-caso-llm

## 1. Settings y dependencia LLM

- [x] 1.1 Agregar extra `[project.optional-dependencies].llm = ["litellm>=1.x"]` a `pyproject.toml` y verificar `uv sync --extra llm` instala sin error
- [x] 1.2 Agregar a `femiscraper/config.py`: `LLM_MODEL: str = "openai/deepseek-v4-flash"`, `LLM_BASE_URL: str = "https://opencode.ai/zen/go/v1"`, `OPENCODE_GO_API_KEY: SecretStr | None = None`, `LLM_Umbral_CONFIANZA: float = 0.0` (renombrado a `LLM_UMBRAL_CONFIANZA`, default sin abstención hasta calibrar). Test unitario: settings cargan valores desde env
- [x] 1.3 Test en `tests/llm/test_settings.py`: `settings.LLM_MODEL` default correcto y `OPENCODE_GO_API_KEY` es `None` sin env (no exponer secrets)

## 2. Prompt UFEM versionado

- [x] 2.1 Crear `data/prompt_ufem.md` con: instrucciones, taxonomía `tipo_caso`, taxonomía UFEM (victima, agresor, vinculo, modalidad, lugar_tipo, departamento, municipio, denuncias_previas, estado_judicial, flags interseccionales), regla de abstención (`confianza`, `requiere_revision`), formato JSON de salida. Verificar: archivo presente y con secciones mínimas
- [x] 2.2 Test en `tests/llm/test_prompt.py`: `cargar_prompt()` lee el archivo; si falta lanza `FileNotFoundError`

## 3. Schema de salida (Pydantic)

- [x] 3.1 Crear `femiscraper/llm/schemas.py` con `ResultadoExtraccion`: `tipo_caso: Literal['femicidio','tentativa','contexto'] | None`, `confianza: float (0..1)`, `requiere_revision: bool`, `victima: str | None`, `victima_edad: int | None`, `agresor: str | None`, `vinculo: str | None`, `modalidad: str | None`, `lugar: str | None`, `lugar_tipo: str | None`, `departamento: str | None`, `municipio: str | None`, `denuncias_previas: bool | None`, `estado_judicial: str | None`, `victima_menor: bool | None`, `victima_trans: bool | None`, `victima_pueblo_orig: bool | None`, `victima_migrante: bool | None`. Test unitario de validación (JSON válido → objeto; tipo inválido → error)
- [x] 3.2 Test: `confianza` fuera de [0,1] rechazada; `tipo_caso` fuera del enumerado rechazado

## 4. ExtractorLLM

- [x] 4.1 Test en `tests/llm/test_extractor.py`: `ExtractorLLM` se construye sin key presente (modo no-editorial: falla con mensaje accionable si se invoca `extraer` sin `OPENCODE_GO_API_KEY`); key presente → instancia creada
- [x] 4.2 Test: `extraer(texto)` con respuesta mock del proveedor devuelve `ResultadoExtraccion` parseado; respuesta no-JSON → `ExtractorError` con la noticia identificada
- [x] 4.3 Test: texto de contexto → `tipo_caso='contexto'` y campos UFEM vacíos; texto de femicidio → campos poblados; `confianza<umbral` → `requiere_revision=True` y `tipo_caso=None`
- [x] 4.4 Implementar `femiscraper/llm/extractor.py`: cliente LiteLLM (temperature 0.1, max_tokens 4096), ensambla prompt (system + user con título/contenido), parsea y valida con Pydantic, mapea `requiere_revision` según `LLM_UMBRAL_CONFIANZA`
- [x] 4.5 Correr — verdes con mock (`responses`/`unittest.mock`), ruff limpio

## 5. Evaluación contra etiquetas doradas

- [x] 5.1 Test en `tests/llm/test_evaluacion.py`: `evaluar_extraccion(procesados: list[dict])` reporta cobertura, precisión por clase sobre no-abstenidas, F1 macro y P/R de víctima/agresor sobre muestra
- [x] 5.2 Test: abstención reduce cobertura pero sube precisión (comportamiento esperado)
- [x] 5.3 Implementar `femiscraper/llm/evaluacion.py` reutilizando métricas de `evaluacion_tipo_caso.py` (4)
- [x] 5.4 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Correr contra `dataset_tipo_caso.csv` (73) con el LLM real (`--dry-run --limit 73`) y registrar el reporte en `docs/capa2-llm.md` (cobertura, precisión por clase, F1 macro, P/R UFEM, modelo+fecha). **Punto de decisión:** si la precisión `femicidio` no supera la del ML (0.683) o el F1 macro no supera 0.813, documentar y evaluar recalibrar prompt/umbral antes de proseguir

## 6. Repository y persistencia

- [x] 6.1 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Agregar `llm_model` (String nullable) y `llm_fecha_extraccion` (DateTime nullable) a `femiscraper/storage/models.py` + micro-migración `0006_llm_fields` (aditiva, reversible) + verificar `alembic check` en sync y downgrade/upgrade
- [x] 6.2 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Test en `tests/storage/test_repository.py`: `cola_relevantes(solo_sin_tipo_caso=True)` excluye `irrelevante` y solo devuelve `tipo_caso IS NULL`
- [x] 6.3 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Test: `persistir_extraccion(id, resultado, force=False)` escribe `tipo_caso`+`score_tipo_caso`+`llm_model`+campos UFEM; con `tipo_caso` manual existente y `force=False` NO reescribe; con `force=True` reescribe
- [x] 6.4 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Test: resultado abstenido persiste `score_tipo_caso` y `llm_model` pero `tipo_caso` queda `NULL`
- [x] 6.5 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Implementar métodos en `femiscraper/storage/repository.py` usando `actualizar_entidades`/`actualizar_contexto_ufem` existentes
- [x] 6.6 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Correr — verdes

## 7. CLI extraer

- [x] 7.1 Test en `tests/test_cli_extraer.py`: `extraer --help` enumera `--model`, `--umbral`, `--limit`, `--dry-run`, `--force`; `--dry-run` no persiste; sin key → exit 1 con mensaje que apunta a `.env`; resumen incluye abstenciones y UFEM
- [x] 7.2 Test: `--limit N` procesa a lo más N noticias
- [x] 7.3 Correr — fallan
- [x] 7.4 Implementar el subcomando `extraer` en `femiscraper/main.py` (dry-run → conteo y distribución; corrida real → persistencia + resumen con abstenciones y UFEM)
- [x] 7.5 Correr — verdes + `ruff check`

## 8. Corrida de producción

- [x] 8.1 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). `extraer --dry-run --limit 50` sobre relevantes y revisar la distribución propuesta
- [x] 8.2 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Revisar a mano ~10 prediciones (`tipo_caso` + campos UFEM) antes de escribir
- [x] 8.3 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Correr `extraer --limit 200` y registrar cobertura, abstenciones y tokens
- [x] 8.4 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Verificar invariante: `SELECT count(*) FROM noticias WHERE tipo_caso IS NOT NULL AND clasificacion <> 'relevante'` = 0
- [x] 8.5 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Verificar que las 73 manuales siguen intactas (sin `--force`)
- [x] 8.6 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Registrar nuevo total de `femicidios_confirmados()` y actualizar `docs/capa2-llm.md`

## 9. Documentación y cierre

- [x] 9.1 Actualizar `docs/capa2-llm.md` con resultados de producción y comparación frente al ML (resultado negativo 2026-08-25)
- [x] 9.2 Actualizar `CLAUDE.md` y `ARCHITECTURE.md` con el esquema de capa 2 vía LLM
- [x] 9.2b **Integrar la capa 2 al orquestador `ingest` como stage final** (`scrape → classify → embed → extraer`), con degradación graceful si falta `OPENCODE_GO_API_KEY`. Tests: el CLI construye 4 stages; stage `extraer` sin key → `skipped_sin_key`; con key → resumen.
- [x] 9.3 Sin verificar al cerrar (vault fuera del repo). Vault: F3b (resultado capa 2 LLM), Plan de pasos (capas), y respaldo de las decisiones (ADR/nota en `mordor-vault`)
- [x] 9.4 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). Suite completa verde + `ruff check` + `alembic check`
- [x] 9.5 Hecho, en producción (cierre 2026-11-22: migración `0006_llm_fields`, `cola_relevantes`/`persistir_extraccion`, CLI `extraer`, `docs/capa2-llm.md`). `docker compose build` y validación del subcomando en la imagen `batch` (serve ya no lleva ML de capa 2)
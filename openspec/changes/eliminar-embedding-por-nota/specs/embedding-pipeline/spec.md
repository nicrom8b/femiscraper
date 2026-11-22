## MODIFIED Requirements

### Requirement: Pipeline maneja fallas individuales sin abortar
Cuando una invocación a `repo.guardar_fragmentos(...)` para una noticia particular falla (ej. dim mismatch puntual), la pipeline SHALL incrementar `stats.fallidas`, loguear el error con el `id` de la noticia, y continuar con la siguiente noticia del batch.

Cuando la invocación a `embedder.embed_documents(batch)` falla con una excepción no-recuperable (incluyendo `RateLimitError` después de los reintentos del embedder), la pipeline SHALL contabilizar las noticias del batch actual como fallidas (`stats.fallidas += len(batch_actual)`) y abortar el run, retornando `PipelineStats` con los conteos parciales.

#### Scenario: Falla individual de persistencia no aborta
- **WHEN** durante el procesamiento, `repo.guardar_fragmentos` falla para la noticia con `id=42` (dim mismatch) pero éxito para las demás del batch
- **THEN** `stats.fallidas >= 1`
- **AND** `stats.procesadas` cuenta solo las exitosas
- **AND** el run continúa procesando los batches siguientes

#### Scenario: Falla del embedder aborta con stats parcial
- **WHEN** `embedder.embed_documents` lanza `RateLimitError` en el tercer batch (después de procesar los dos primeros con éxito)
- **THEN** `pipeline.run()` retorna `PipelineStats` con `procesadas` reflejando los dos primeros batches
- **AND** el batch fallido se cuenta en `stats.fallidas`

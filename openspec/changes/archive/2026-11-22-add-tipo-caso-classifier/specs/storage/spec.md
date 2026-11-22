## ADDED Requirements

### Requirement: Columna score_tipo_caso

El modelo `Noticia` SHALL incluir `score_tipo_caso` (Float, nullable, default `NULL`), análoga a `score_clasificacion`. Registra la probabilidad máxima que el sub-clasificador asignó a la noticia, tanto si se etiquetó como si se abstuvo. SHALL agregarse mediante migración Alembic aditiva, sin remapeo de datos existentes.

#### Scenario: la migración es aditiva y reversible
- **WHEN** se aplica y luego se revierte la migración `0005`
- **THEN** el schema vuelve al estado previo sin pérdida de datos en `tipo_caso`, y `alembic check` queda en sync

#### Scenario: las filas anotadas a mano quedan sin score
- **WHEN** se aplica la migración sobre el corpus actual
- **THEN** las 73 noticias con `tipo_caso` manual tienen `score_tipo_caso = NULL`

### Requirement: Cola de candidatos a sub-clasificación

`NoticiaRepository` SHALL exponer un método que devuelva las noticias con `clasificacion = 'relevante' AND tipo_caso IS NULL`, en lotes, para alimentar `subclassify`.

#### Scenario: la cola excluye las ya sub-clasificadas
- **WHEN** una noticia recibe `tipo_caso` en una corrida
- **THEN** deja de aparecer en la cola de la corrida siguiente

#### Scenario: la cola excluye irrelevantes
- **WHEN** se consulta la cola
- **THEN** ninguna noticia con `clasificacion <> 'relevante'` está incluida

### Requirement: Cola de revisión manual

`NoticiaRepository` SHALL exponer un método que devuelva las noticias donde el modelo se abstuvo (`tipo_caso IS NULL AND score_tipo_caso IS NOT NULL`), ordenadas por `score_tipo_caso` descendente, para priorizar la anotación humana por las más cercanas al umbral.

#### Scenario: la cola de revisión prioriza las casi-decididas
- **WHEN** se consulta la cola de revisión
- **THEN** las noticias vienen ordenadas de mayor a menor `score_tipo_caso`

## MODIFIED Requirements

### Requirement: femicidios_confirmados cubre el corpus sub-clasificado

`NoticiaRepository.femicidios_confirmados()` SHALL seguir filtrando por `tipo_caso IN ('femicidio', 'tentativa')`, sin distinguir el origen de la etiqueta. Su cobertura crece con la sub-clasificación automática sin cambio de firma ni de semántica.

#### Scenario: incluye manuales y automáticas
- **WHEN** existen noticias con `tipo_caso = 'femicidio'` anotadas a mano y otras asignadas por el modelo
- **THEN** el método devuelve ambas

#### Scenario: excluye contexto
- **WHEN** una noticia tiene `tipo_caso = 'contexto'`
- **THEN** no aparece en el resultado

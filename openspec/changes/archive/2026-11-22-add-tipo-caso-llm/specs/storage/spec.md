## ADDED Requirements

### Requirement: Cola de noticias relevantes para extracción LLM

`NoticiaRepository` SHALL exponer un método que devuelva las noticias con `clasificacion = 'relevante'` para alimentar la extracción LLM, en lotes, opcionalmente restringido a las aún sin `tipo_caso` (cola de candidatos) o por límite. SHALL excluir `irrelevante` y `sin_clasificar`.

#### Scenario: la cola excluye irrelevantes
- **WHEN** se consulta la cola
- **THEN** ninguna noticia con `clasificacion <> 'relevante'` está incluida

#### Scenario: la cola puede restringirse a sin-sub-clasificar
- **WHEN** se consulta la cola con `solo_sin_tipo_caso=True`
- **THEN** solo aparecen noticias con `tipo_caso IS NULL`

## MODIFIED Requirements

### Requirement: Persistencia del resultado de extracción

`NoticiaRepository` SHALL persistir un resultado de extracción LLM en una sola operación: `tipo_caso` (nullable), `score_tipo_caso`, `llm_model`, `llm_fecha_extraccion`, campos UFEM (JSONB `victimas`/`agresores`/`lugares` y columnas `vinculo`, `modalidad`, `lugar_tipo`, `departamento`, `municipio`, `denuncias_previas`, `estado_judicial`). SHALL NOT sobrescribir `tipo_caso` cuando ya existe a menos que `force=True`.

#### Scenario: persiste clasificación y campos UFEM juntos
- **WHEN** un resultado incluye `tipo_caso` y campos UFEM
- **THEN** se escriben todos en una transacción, registrando modelo y fecha

#### Scenario: abstención persiste score sin tipo_caso
- **WHEN** un resultado es abstenido (`requiere_revision=True`)
- **THEN** `tipo_caso` queda `NULL`, pero `score_tipo_caso`, `llm_model` y `llm_fecha_extraccion` se escriben

#### Scenario: no sobrescribe manual sin force
- **WHEN** una noticia tiene `tipo_caso` manual y se persiste un resultado sin `force`
- **THEN** no se modifica `tipo_caso` ni sus campos UFEM
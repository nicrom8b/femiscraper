## MODIFIED Requirements

### Requirement: Las etiquetas manuales no se sobrescriben sin flag

El extractor SHALL NOT reescribir `tipo_caso` en noticias que ya lo tienen ni en noticias con `tipo_caso_origen = 'manual'`, salvo que se invoque con el flag explícito de sobrescritura (`--force`); en ese caso el origen vuelve a `llm`. SHALL NOT escribir `tipo_caso` en noticias `irrelevante`, preservando la invariante `tipo_caso IN (femicidio, tentativa, contexto) ⟹ clasificacion = 'relevante'`.

#### Scenario: noticia manual intacta
- **WHEN** una noticia tiene `tipo_caso = 'femicidio'` con `tipo_caso_origen = 'manual'` y el modelo predice `contexto` con alta confianza, y no se pasa el flag
- **THEN** su `tipo_caso`, `tipo_caso_origen` y `fuera_de_jujuy` no cambian

#### Scenario: force pisa lo manual y lo marca como llm
- **WHEN** se persiste una extracción con `force=True` sobre una noticia manual
- **THEN** queda con el `tipo_caso` del modelo, `tipo_caso_origen = 'llm'` y `llm_model` cargado

#### Scenario: irrelevante nunca recibe tipo_caso
- **WHEN** se ejecuta el extractor sobre un corpus con noticias `irrelevante`
- **THEN** ninguna de ellas cambia su `tipo_caso`

### Requirement: Reversibilidad

Las filas escritas por el extractor SHALL ser distinguibles de las manuales por `tipo_caso_origen = 'llm'` y `llm_model IS NOT NULL`. `resetear_extraccion_llm` SHALL tocar solo esas filas, de modo que la extracción automática pueda revertirse sin afectar las correcciones manuales ni las 73 doradas.

#### Scenario: revertir lo automático conserva lo manual
- **WHEN** se ejecuta `resetear_extraccion_llm`
- **THEN** las noticias con `tipo_caso_origen = 'manual'` conservan `tipo_caso`, `clasificacion`, `fuera_de_jujuy` y sus campos UFEM

#### Scenario: un rechazo confirmado a mano no vuelve a la cola
- **WHEN** una noticia `no_aplica` fue confirmada a mano y se ejecuta `resetear_extraccion_llm`
- **THEN** sigue `irrelevante` con `tipo_caso = 'no_aplica'`

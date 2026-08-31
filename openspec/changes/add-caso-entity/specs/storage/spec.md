## ADDED Requirements

### Requirement: caso_id agrupa noticias del mismo caso

`noticias` SHALL tener una columna `caso_id` (Integer, nullable, indexada). SHALL cumplirse el invariante `caso_id IS NOT NULL ⟹ tipo_caso IN ('femicidio', 'tentativa')`.

#### Scenario: las notas que no son de caso no se resuelven
- **GIVEN** noticias con `tipo_caso` en `contexto` o `no_aplica`
- **WHEN** corre la resolución
- **THEN** su `caso_id` queda en NULL

## MODIFIED Requirements

### Requirement: femicidios_confirmados devuelve casos

`femicidios_confirmados()` SHALL devolver casos y no noticias. Antes devolvía una fila por nota, lo que multiplicaba el conteo por la cobertura mediática.

#### Scenario: cobertura extensa de un caso
- **GIVEN** un caso con 33 noticias
- **WHEN** se llama a `femicidios_confirmados()`
- **THEN** aparece una sola vez

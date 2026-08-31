## ADDED Requirements

### Requirement: Subcomando resolver-casos

La CLI SHALL agregar `resolver-casos` con los flags `--dry-run`, `--reset` y `--limit`.

#### Scenario: help lista los flags
- **WHEN** se ejecuta `resolver-casos --help`
- **THEN** la salida menciona `--dry-run`, `--reset` y `--limit`

#### Scenario: dry-run no escribe
- **WHEN** se ejecuta con `--dry-run`
- **THEN** no se modifica ningún `caso_id` y se imprimen los grupos propuestos indicando la regla de cada merge

#### Scenario: reset preserva las decisiones manuales
- **WHEN** se ejecuta con `--reset`
- **THEN** todos los `caso_id` quedan en NULL y `casos_merge_manual` queda intacta

#### Scenario: el resumen destaca lo que hay que revisar
- **WHEN** termina una corrida
- **THEN** el resumen informa cuántos merges produjo cada regla y señala los de `trigramas` como pendientes de revisión

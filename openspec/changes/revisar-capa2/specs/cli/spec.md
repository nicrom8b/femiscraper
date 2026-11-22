## ADDED Requirements

### Requirement: Subcomando revisar-capa2
El CLI SHALL exponer `revisar-capa2` con los subcomandos `cola {dudas,rechazos}`, `muestra rechazos --semilla S --n N`, `corregir --id N --tipo T [--fuera-de-jujuy true|false] --origen O [--semilla S] --por P [--nota TEXTO]`, `confirmar --id N --origen O [--semilla S] --por P [--nota TEXTO]`, `indicadores` y `exportar --salida RUTA`. Los errores de validación SHALL salir con código 1 y un mensaje claro, sin escribir.

#### Scenario: corregir desde el CLI
- **WHEN** se ejecuta `revisar-capa2 corregir --id 10 --tipo tentativa --origen cola_priorizada --por jr`
- **THEN** la nota 10 queda `tentativa` y `manual` y se imprime el antes y el después

#### Scenario: muestra sin semilla
- **WHEN** se ejecuta `revisar-capa2 corregir ... --origen muestra_aleatoria` sin `--semilla`
- **THEN** sale con código 1 y no modifica la nota

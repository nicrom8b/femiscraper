## ADDED Requirements

### Requirement: Subcomando subclassify puebla la capa 2

La CLI SHALL agregar un subcomando `subclassify` que sub-clasifique en lotes las noticias `relevante` sin `tipo_caso`. SHALL aceptar los flags:

- `--model` (default: `models/subclassifier.joblib`) — artefacto del sub-clasificador
- `--batch-size` (default: el mismo de `classify`) — tamaño de lote
- `--umbral` (default: `UMBRAL_TIPO_CASO`) — umbral de abstención
- `--dry-run` — informa cuántas noticias serían sub-clasificadas y con qué distribución, sin escribir

#### Scenario: subclassify --help lista los flags
- **WHEN** se ejecuta `femiscraper subclassify --help`
- **THEN** la salida menciona `--model`, `--batch-size`, `--umbral` y `--dry-run`

#### Scenario: resumen con abstenciones
- **WHEN** termina una corrida
- **THEN** stdout muestra el total procesado, el count por cada `tipo_caso` asignado y el count de abstenciones

#### Scenario: dry-run no escribe
- **WHEN** se ejecuta con `--dry-run`
- **THEN** no se modifica ninguna fila y se informa la distribución que se habría escrito

#### Scenario: modelo ausente falla con mensaje accionable
- **WHEN** el artefacto del sub-clasificador no existe
- **THEN** el proceso sale con código 1 e indica el comando de entrenamiento que lo genera

### Requirement: El subcomando train acepta el esquema de capa 2

El subcomando `train` SHALL aceptar entrenar el sub-clasificador de `tipo_caso` sin romper el entrenamiento de la capa 1, seleccionando el esquema mediante flag explícito.

#### Scenario: entrenar la capa 2
- **WHEN** se invoca `train` apuntando a `dataset_tipo_caso.csv` con el esquema de capa 2
- **THEN** se genera `models/subclassifier.joblib` y se reportan cobertura, precisión por clase, matriz de confusión y F1 macro

#### Scenario: el entrenamiento de la capa 1 no cambia
- **WHEN** se invoca `train` sin el flag de capa 2
- **THEN** el comportamiento es idéntico al actual (clasificador binario, `models/classifier.joblib`)

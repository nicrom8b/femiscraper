## ADDED Requirements

### Requirement: Un caso se identifica por el conjunto de sus víctimas

El sistema SHALL agrupar noticias en casos usando el **conjunto** normalizado de nombres de víctima, no un nombre individual. Dos noticias SHALL pertenecer al mismo caso si sus conjuntos son iguales o si uno contiene al otro.

#### Scenario: permutaciones del mismo caso multivíctima
- **GIVEN** cinco noticias del triple femicidio de Florencio Varela que listan las tres víctimas en órdenes distintos
- **WHEN** corre la resolución
- **THEN** las cinco reciben el mismo `caso_id` y el caso registra 3 víctimas

#### Scenario: nota que menciona solo una de las víctimas
- **GIVEN** una noticia que menciona solo a una de las tres víctimas de un caso ya resuelto
- **WHEN** corre la resolución
- **THEN** cae en el mismo caso (contención de conjuntos)

### Requirement: Matching en cascada con trazabilidad de la regla

La resolución SHALL aplicar tres reglas en orden y detenerse en la primera que acierte: (1) igualdad tras normalizar, (2) subconjunto de tokens, (3) similitud por trigramas sobre el apellido. Cada asignación SHALL registrar qué regla la produjo.

#### Scenario: forma corta y forma larga del mismo nombre
- **WHEN** se resuelven *Tamara Fierro* y *Tamara Soledad Fierro*
- **THEN** quedan en un caso, con la regla `subconjunto`

#### Scenario: error de tipeo de la fuente
- **WHEN** se resuelven *Morena Verri* y *Morena Verdi*
- **THEN** quedan en un caso, con la regla `trigramas`

#### Scenario: los merges dudosos se pueden aislar
- **WHEN** se listan los merges de una corrida
- **THEN** los producidos por `trigramas` se pueden filtrar aparte, porque son los que necesitan revisión humana

### Requirement: Las víctimas sin identificar nunca se agrupan

Una noticia cuya víctima es "sin identificar" SHALL recibir un `caso_id` propio. El sistema SHALL NOT agrupar dos noticias por el hecho de que ninguna identifique a su víctima.

#### Scenario: dos notas sin víctima identificada
- **GIVEN** dos noticias `femicidio` con víctima "sin identificar"
- **WHEN** corre la resolución
- **THEN** reciben `caso_id` distintos

### Requirement: El override manual prevalece sobre el algoritmo

La tabla `casos_merge_manual` SHALL registrar decisiones humanas de unir o separar. La resolución automática SHALL respetarlas y SHALL NOT sobrescribirlas en corridas sucesivas.

#### Scenario: separación forzada
- **GIVEN** un `separar` registrado entre dos claves que el algoritmo uniría
- **WHEN** corre la resolución
- **THEN** quedan en casos distintos

#### Scenario: unión forzada
- **GIVEN** un `unir` registrado entre dos claves que el algoritmo no uniría
- **WHEN** corre la resolución
- **THEN** quedan en el mismo caso

#### Scenario: idempotencia
- **WHEN** la resolución corre dos veces seguidas
- **THEN** los `caso_id` resultantes son los mismos y las decisiones manuales siguen en pie

### Requirement: El conteo separa lo identificado de lo no identificable

`contar_casos()` SHALL devolver el par (casos identificados, notas sin víctima identificada) y SHALL NOT devolver un total que los sume.

#### Scenario: un caso con mucha cobertura cuenta una vez
- **GIVEN** un caso con 33 noticias
- **WHEN** se cuenta
- **THEN** aporta 1 al total de casos

#### Scenario: el total no se mezcla
- **WHEN** se pide el conteo
- **THEN** las notas sin víctima identificada se informan como una cifra aparte, porque pueden ser un caso o muchos y el texto no permite saberlo

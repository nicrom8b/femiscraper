## MODIFIED Requirements

### Requirement: buscar_por_similitud acepta listas en clasificacion y fuente
`NoticiaRepository.buscar_por_similitud(vec, top_k, filtros)` SHALL aceptar que los valores de `filtros["clasificacion"]` y `filtros["fuente"]` sean `str` (escalar, comportamiento previo) O `list | tuple | set | frozenset` (multi-valor). Cuando se pasa una colección, SHALL usar `Noticia.clasificacion.in_(list(val))` en lugar de `==`. Cuando se pasa un escalar, SHALL mantener el comportamiento previo (`== val`). Los filtros `fecha_desde` y `fecha_hasta` no cambian.

#### Scenario: filtro clasificacion con lista incluye múltiples valores
- **WHEN** `buscar_por_similitud(vec, top_k=10, filtros={"clasificacion": ["femicidio", "tentativa"]})`
- **THEN** sólo se retornan noticias con `clasificacion IN ('femicidio', 'tentativa')`

#### Scenario: filtro fuente con lista incluye múltiples fuentes
- **WHEN** `buscar_por_similitud(vec, top_k=10, filtros={"fuente": ["todojujuy", "pregon"]})`
- **THEN** sólo se retornan noticias con `fuente IN ('todojujuy', 'pregon')`

#### Scenario: filtro escalar (comportamiento previo) sigue funcionando
- **WHEN** `buscar_por_similitud(vec, top_k=5, filtros={"clasificacion": "femicidio"})`
- **THEN** sólo se retornan noticias con `clasificacion = 'femicidio'` (sin cambio)

#### Scenario: filtros fecha siguen funcionando con lista de clasificacion
- **WHEN** `buscar_por_similitud(vec, top_k=5, filtros={"clasificacion": ["femicidio"], "fecha_desde": date(2025, 1, 1)})`
- **THEN** se aplican ambos filtros: clasificacion IN + fecha >=

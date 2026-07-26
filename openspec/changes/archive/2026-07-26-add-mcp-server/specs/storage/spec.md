## ADDED Requirements

### Requirement: NoticiaRepository.obtener_por_id devuelve una noticia por su PK o None

El sistema SHALL extender `NoticiaRepository` con `obtener_por_id(id: int) -> Noticia | None`. SHALL usar `self._session.get(Noticia, id)` para hacer fetch eficiente por primary key. SHALL retornar la instancia `Noticia` completa si existe, o `None` si no.

#### Scenario: id existente retorna la Noticia
- **WHEN** la DB tiene una noticia con `id=847` y se invoca `repo.obtener_por_id(847)`
- **THEN** se retorna una instancia `Noticia` con `id == 847` y todos sus campos cargados

#### Scenario: id inexistente retorna None
- **WHEN** no hay ninguna noticia con `id=999999` y se invoca `repo.obtener_por_id(999999)`
- **THEN** se retorna `None` sin levantar excepción

### Requirement: NoticiaRepository.agregados devuelve conteos por clasificación, fuente y departamento

El sistema SHALL extender `NoticiaRepository` con `agregados(fecha_desde: date | None = None, fecha_hasta: date | None = None) -> dict[str, Any]`. SHALL retornar un dict con la forma:

```python
{
    "total": int,
    "por_clasificacion": dict[str, int],
    "por_fuente": dict[str, int],
    "por_departamento": dict[str, int],
}
```

SHALL aplicar los filtros `fecha_desde` y `fecha_hasta` (cuando no-None) a las 4 agregaciones de manera consistente. SHALL omitir entradas con count 0 de cada dict (e.g. si ninguna noticia tiene departamento=null, no aparece `null` como clave). SHALL ejecutar las agregaciones de forma eficiente (idealmente un solo query con CTEs o sub-selects, pero múltiples queries son aceptables si la performance lo permite).

#### Scenario: sin rango cuenta todo el corpus
- **WHEN** la DB tiene 100 noticias (60 femicidio, 40 irrelevante) y se invoca `repo.agregados()`
- **THEN** `total == 100`, `por_clasificacion["femicidio"] == 60`, `por_clasificacion["irrelevante"] == 40`

#### Scenario: con rango filtra y cuenta solo lo del rango
- **WHEN** se invoca `repo.agregados(fecha_desde=date(2025, 1, 1), fecha_hasta=date(2025, 12, 31))`
- **THEN** el resultado cuenta solo noticias con `fecha` en 2025

#### Scenario: corpus vacío en el rango retorna ceros
- **WHEN** no hay noticias en el rango pedido
- **THEN** `total == 0` y los 3 dicts son `{}` (vacíos, no con claves en 0)

#### Scenario: agregados es consistente con el total
- **WHEN** se invoca `repo.agregados()` sobre un corpus
- **THEN** `sum(por_clasificacion.values()) == total` (toda noticia tiene clasificación)
- **AND** `sum(por_fuente.values()) == total` (toda noticia tiene fuente)

### Requirement: NoticiaRepository.listar_por_filtros expone consulta por metadatos estructurados

El sistema SHALL extender `NoticiaRepository` con:

```
listar_por_filtros(
    fuente: str | None = None,
    departamento: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    clasificacion: list[str] | None = None,
    limit: int = 50,
) -> list[Noticia]
```

SHALL aplicar cada filtro no-None a un query base sobre `Noticia` combinándolos con AND, y SHALL aplicar `.limit(limit)` antes de ejecutar. SHALL ordenar por `fecha DESC` para devolver primero las más recientes. SHALL retornar lista (posiblemente vacía).

#### Scenario: filtra por fuente
- **WHEN** se invoca `repo.listar_por_filtros(fuente="pregon", limit=10)`
- **THEN** todas las noticias retornadas tienen `fuente == "pregon"`

#### Scenario: combina varios filtros con AND
- **WHEN** se invoca `repo.listar_por_filtros(fuente="todojujuy", clasificacion=["femicidio"], fecha_desde=date(2024,1,1))`
- **THEN** todas las noticias matchean los 3 filtros simultáneamente

#### Scenario: limit acota el resultado
- **WHEN** existen 100 matches y se pide `limit=5`
- **THEN** `len(result) == 5`

#### Scenario: ordenado por fecha descendente
- **WHEN** se invoca `repo.listar_por_filtros(fuente="pregon", limit=10)`
- **THEN** el resultado está ordenado por `fecha` descendente

## MODIFIED Requirements

### Requirement: NoticiaRepository.buscar_texto acepta limit

El sistema SHALL extender la signature actual de `buscar_texto` a `buscar_texto(termino: str, limit: int | None = None) -> list[Noticia]`. Cuando `limit` es `None` SHALL preservar el comportamiento previo (sin limit, devuelve todas las coincidencias). Cuando `limit` es un int positivo SHALL aplicar `.limit(limit)` al query. Esto preserva backwards-compatibility con los callers existentes que no pasan `limit`.

#### Scenario: sin limit devuelve todas las coincidencias
- **WHEN** existen 50 matches y se invoca `repo.buscar_texto("foo")` (sin limit)
- **THEN** se retornan los 50

#### Scenario: con limit acota el resultado
- **WHEN** existen 50 matches y se invoca `repo.buscar_texto("foo", limit=10)`
- **THEN** se retornan exactamente 10

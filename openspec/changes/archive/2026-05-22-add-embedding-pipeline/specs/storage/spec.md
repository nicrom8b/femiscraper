## ADDED Requirements

### Requirement: Índice HNSW sobre la columna embedding
El sistema SHALL incluir una migración Alembic `0003_hnsw_index.py` que cree el índice `idx_noticias_embedding_hnsw` con:
- Algoritmo: HNSW.
- Operador: `vector_cosine_ops` (distancia coseno).
- Parámetros: `m = 16`, `ef_construction = 64`.

El `downgrade()` SHALL hacer `DROP INDEX` del mismo nombre.

#### Scenario: Migración crea el índice HNSW
- **WHEN** se aplica `alembic upgrade head` con la migración `0003_hnsw_index.py` pendiente
- **THEN** el índice `idx_noticias_embedding_hnsw` existe sobre la tabla `noticias`
- **AND** usa el algoritmo HNSW con el operador `vector_cosine_ops`

#### Scenario: Downgrade dropea el índice
- **WHEN** se aplica `alembic downgrade -1` con `0003_hnsw_index` ya aplicada
- **THEN** el índice `idx_noticias_embedding_hnsw` no existe
- **AND** la columna `embedding` y los datos en ella permanecen intactos

#### Scenario: Migración es aplicable sobre tabla vacía o poblada
- **WHEN** se aplica la migración sobre una tabla `noticias` con 0 vectores
- **THEN** el índice se crea sin error (aunque su utilidad sea nula hasta poblar)
- **AND** queries posteriores con `buscar_por_similitud` funcionan correctamente

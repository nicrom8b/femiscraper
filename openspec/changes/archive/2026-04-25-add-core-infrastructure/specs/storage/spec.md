## ADDED Requirements

### Requirement: Alembic env configurado para leer DB_URL de settings

`alembic/env.py` SHALL importar `femiscraper.config.settings` y usar `settings.DB_URL`
como `sqlalchemy.url` para todas las operaciones de migración (online y offline mode).
El archivo `alembic.ini` NO SHALL contener ninguna URL de base de datos.

#### Scenario: Migración online lee DB_URL desde settings

- **WHEN** se ejecuta `uv run alembic upgrade head` con `.env` presente
- **THEN** Alembic se conecta a la URL declarada en `settings.DB_URL`
- **AND** no requiere modificar `alembic.ini`

### Requirement: Migración inicial crea enums antes de la tabla

`0001_initial.py` SHALL crear los tres tipos enum nativos de Postgres
(`clasificacion_enum`, `contexto_femicida_enum`, `estado_judicial_enum`)
con `op.execute("CREATE TYPE ...")` BEFORE crear la tabla `noticias`.
El `downgrade()` SHALL eliminar la tabla y los tres tipos en orden inverso.

#### Scenario: Primera migración aplica sin errores

- **WHEN** se ejecuta `alembic upgrade head` contra una base de datos vacía
- **THEN** la tabla `noticias` existe con todas las columnas del spec
- **AND** los tres enums existen como tipos nativos de Postgres
- **AND** los siete índices declarados en `storage.md` existen

#### Scenario: Rollback de la migración inicial limpia completamente

- **WHEN** se ejecuta `alembic downgrade -1` después de aplicar `0001_initial`
- **THEN** la tabla `noticias` no existe
- **AND** los tres tipos enum no existen

### Requirement: NoticiaRepository recibe Session por constructor

`NoticiaRepository.__init__` SHALL aceptar un parámetro `session: Session` de SQLAlchemy.
El repository NO SHALL crear ni cerrar sesiones internamente.

#### Scenario: Inyección de sesión en tests

- **WHEN** un test pasa una sesión de test al constructor de `NoticiaRepository`
- **THEN** todas las operaciones del repository usan esa sesión
- **AND** el test puede hacer rollback de la transacción sin efectos secundarios

### Requirement: conftest.py provee fixtures de Postgres real

`tests/conftest.py` SHALL proveer al menos:
- Un fixture `db_session` de scope `function` que entregue una `Session` de SQLAlchemy
  conectada a una instancia Postgres temporal (via `pytest-postgresql` o service container).
- Un fixture `make_raw_article` (factory) que construya `RawArticle` con valores válidos por defecto,
  permitiendo sobreescribir campos individuales por keyword argument.

#### Scenario: Fixture de sesión entrega Postgres real

- **WHEN** un test usa el fixture `db_session`
- **THEN** recibe una `Session` conectada a una instancia Postgres (no SQLite, no mock)
- **AND** el schema de `noticias` existe en esa instancia

#### Scenario: Factory de RawArticle produce artículo válido

- **WHEN** un test llama `make_raw_article()` sin argumentos
- **THEN** recibe un `RawArticle` con `url`, `titulo`, `contenido`, `fecha` y `fuente` no nulos
- **AND** `fecha >= date(2025, 1, 1)` (no viola `FECHA_LIMITE`)

## Context

El repositorio tiene `femiscraper/{scrapers,storage,pipeline}/__init__.py` vacíos y ningún código.
Las specs `scraping.md` y `storage.md` están completas y validadas con la co-directora.
Este design cubre las decisiones de implementación que van de los specs al código concreto.

Stack confirmado: Python 3.13, uv, SQLAlchemy 2.0, Alembic, psycopg3, pytest-postgresql.

## Goals / Non-Goals

**Goals:**
- Implementar exactamente lo que `scraping.md` y `storage.md` especifican, sin inventar
- Dejar el camino limpio para que cada scraper individual (changes #3–#12) solo agregue `scrapers/<fuente>.py` + sus tests
- Tener un ciclo de test completo con Postgres real desde el primer commit

**Non-Goals:**
- ScraperRunner (change #13)
- Cualquier scraper concreto
- Pipeline cleaner/normalizer (change #13)
- `main.py` CLI

## Decisions

### D1: `alembic/env.py` importa `femiscraper.config.settings` directamente

**Decisión:** `env.py` hace `from femiscraper.config import settings` y usa `settings.DB_URL`.

**Por qué:** evita duplicar la fuente de verdad de la URL. Alembic corre con `uv run alembic`, que activa el virtualenv y expone el package.

**Alternativa descartada:** hardcodear la URL en `alembic.ini` o leerla con `os.getenv`. Fragmenta la config en dos lugares.

### D2: Migración inicial escrita a mano (no `--autogenerate`)

**Decisión:** `0001_initial.py` se escribe manualmente con `op.execute()` para los `CREATE TYPE` y `op.create_table()` para la tabla.

**Por qué:** `--autogenerate` no detecta correctamente los enums de Postgres (`SAEnum` con `native_enum=True`) en la primera migración — genera DDL incompleto o los omite. Escribir la migración a mano garantiza que los `CREATE TYPE ... AS ENUM` aparecen antes del `CREATE TABLE`.

**Alternativa descartada:** `Base.metadata.create_all()` — prohibido por REQ-STR-03.

### D3: `pytest-postgresql` para tests de repository (no mock)

**Decisión:** `conftest.py` usa `pytest-postgresql` para levantar una instancia Postgres temporal por sesión de test. Los tests de repository corren contra Postgres real.

**Por qué:** REQ-TEST-01 especifica "test de integración con la DB real". Los mocks de SQLAlchemy no capturan comportamiento específico de Postgres (enums nativos, JSONB, restricciones UNIQUE).

**Alternativa descartada:** `responses` + mock de session — suficiente para tests HTTP (scrapers), pero inadecuado para validar el schema y la lógica de deduplicación.

### D4: `GuardarResult` como `str, Enum`

**Decisión:** `GuardarResult(str, Enum)` con valores `"guardada"`, `"duplicada"`, `"invalida"`.

**Por qué:** permite comparación con strings en logs sin perder el tipo. Alineado con el spec de `storage.md`.

### D5: `NoticiaRepository` recibe `Session` por constructor

**Decisión:** `NoticiaRepository.__init__(self, session: Session)` — no crea su propia sesión.

**Por qué:** facilita el testing (inyectar sesión de test con transaction rollback) y evita acoplar el repo a la gestión del ciclo de vida de la conexión.

### D6: `expire_on_commit=False` en `SessionLocal`

**Decisión:** `SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)`.

**Por qué:** sin esto, acceder a atributos de `Noticia` después de `commit()` dispara una nueva query al haber expirado el objeto. El caller de `guardar()` espera poder leer la `Noticia` retornada sin mantener la sesión abierta.

## Risks / Trade-offs

- **pytest-postgresql requiere `pg_ctl` en el host** → en macOS con `brew install postgresql` funciona. En CI (CircleCI/GitHub Actions) se usa el service container de Postgres — revisar si `pytest-postgresql` se configura para conectar a ese service en lugar de levantar uno propio (variable de entorno `PYTEST_PG_*`). Mitigación: documentar en `README.md` y en el fixture de conftest.

- **Migración manual puede divergir de models.py** → riesgo bajo en el arranque (schema simple), pero aumenta con el tiempo. Mitigación: correr `alembic check` en CI para detectar divergencias.

- **`SAEnum` con `native_enum=True` y múltiples migraciones** → agregar un valor a un enum en Postgres requiere `ALTER TYPE ... ADD VALUE` (no puede revertirse en la misma transacción). Las fases F3/F4 van a agregar valores. Mitigación: ya documentado en `storage.md`; cada cambio de enum es su propia migración.

## Migration Plan

1. `docker compose up -d postgres` (Postgres ya en marcha)
2. `uv run alembic upgrade head` — aplica `0001_initial` (crea enums + tabla)
3. `uv run pytest tests/storage/ -v` — valida schema y repository
4. `docker compose exec postgres psql -U femiscraper -d femiscraper -c "\d noticias"` — confirmación manual

Rollback: `uv run alembic downgrade -1` (el `downgrade()` de `0001_initial` hace `DROP TABLE` + `DROP TYPE` × 3).

## Open Questions

_(ninguna — todos los requisitos están especificados y las decisiones tomadas)_

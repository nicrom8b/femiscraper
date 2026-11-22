# Spec: Storage — Persistencia y Acceso a Datos

**Capacidad:** `storage`
**Fase TF:** F2 (modelo base) → F3 (campos NLP/UFEM) → F4 (embedding)
**Estado:** base — validado con co-directora 2026-04-18
**Última actualización:** 2026-11-22 (vector por nota eliminado)

---

## Overview

La capa de storage es la fuente de verdad persistente del sistema. Centraliza el acceso a datos
mediante el patrón Repository, desacoplando la lógica de negocio del motor de base de datos.

Toda fase del sistema (F2 scraping, F3 NLP, F4 embedding, F5 RAG, F6 MCP) accede a los datos
exclusivamente a través de `NoticiaRepository` — nunca directamente a las tablas.

**Motor:** PostgreSQL 16 tanto en desarrollo como en producción — vía `docker compose`.
**Por qué Postgres también en dev:** evitar diferencias de comportamiento con SQLite
(Enums nativos, manejo de JSONB, concurrencia, plpgsql). Dev/prod parity desde el día 1.

**ORM:** SQLAlchemy 2.0
**Migraciones:** Alembic desde el día 1 (el schema va a evolucionar en F3 y F4).

---

## Modelo de datos

### Tabla `noticias`

Una fila = un artículo periodístico.

| Columna | Tipo | Nullable | Default | Completa en |
|---|---|---|---|---|
| `id` | BIGSERIAL PK | NO | — | F2 |
| `url` | VARCHAR(512) UNIQUE | NO | — | F2 |
| `fuente` | VARCHAR(100) | NO | — | F2 |
| `titulo` | VARCHAR(512) | NO | — | F2 |
| `contenido` | TEXT | NO | — | F2 |
| `contenido_crudo` | TEXT | SÍ | NULL | F2 |
| `fecha` | DATE | NO | — | F2 |
| `fecha_scraping` | TIMESTAMPTZ | NO | `now()` | F2 |
| `clasificacion` | ENUM `clasificacion_enum` | NO | `sin_clasificar` | F3 |
| `score_clasificacion` | REAL | SÍ | NULL | F3 |
| `victimas` | JSONB | SÍ | NULL | F3 |
| `agresores` | JSONB | SÍ | NULL | F3 |
| `lugares` | JSONB | SÍ | NULL | F3 |
| `contexto_femicida` | ENUM `contexto_femicida_enum` | NO | `sin_clasificar` | F3 |
| `vinculo` | VARCHAR(100) | SÍ | NULL | F3 |
| `modalidad` | VARCHAR(100) | SÍ | NULL | F3 |
| `lugar_tipo` | VARCHAR(100) | SÍ | NULL | F3 |
| `departamento` | VARCHAR(100) | SÍ | NULL | F3 |
| `municipio` | VARCHAR(100) | SÍ | NULL | F3 |
| `denuncias_previas` | BOOLEAN | SÍ | NULL | F3 |
| `estado_judicial` | ENUM `estado_judicial_enum` | NO | `sin_dato` | F3 |
| `victima_menor` | BOOLEAN | SÍ | NULL | F3 |
| `victima_adulta_mayor` | BOOLEAN | SÍ | NULL | F3 |
| `victima_trans` | BOOLEAN | SÍ | NULL | F3 |
| `victima_migrante` | BOOLEAN | SÍ | NULL | F3 |
| `victima_pueblo_orig` | BOOLEAN | SÍ | NULL | F3 |
| `victima_discapacidad` | BOOLEAN | SÍ | NULL | F3 |
| `embedding` | vector(768) | SÍ | NULL | F4 |
| `embedding_model` | VARCHAR(100) | SÍ | NULL | F4 |
| `embedding_at` | TIMESTAMPTZ | SÍ | NULL | F4 |

### Enums (tipos Postgres nativos)

```sql
CREATE TYPE clasificacion_enum AS ENUM (
    'femicidio', 'tentativa', 'irrelevante', 'sin_clasificar'
);

CREATE TYPE contexto_femicida_enum AS ENUM (
    'intimo_familiar', 'sexual', 'criminalidad_organizada',
    'travesticidio', 'otro', 'sin_clasificar'
);

CREATE TYPE estado_judicial_enum AS ENUM (
    'en_investigacion', 'imputado', 'procesado',
    'condenado', 'sobreseido', 'sin_dato'
);
```

Cada vez que se agrega un valor a un enum, se requiere una migración Alembic (`ALTER TYPE ... ADD VALUE`).

### Schemas Pydantic para JSONB

Los campos `victimas`, `agresores`, `lugares` se validan con Pydantic antes de persistir.

```python
# storage/schemas.py
from pydantic import BaseModel

class Victima(BaseModel):
    nombre: str
    edad: int | None = None

class Agresor(BaseModel):
    nombre: str

class Lugar(BaseModel):
    nombre: str
    tipo: str | None = None
```

### Índices

| Índice | Columna(s) | Razón |
|---|---|---|
| PRIMARY | `id` | — |
| UNIQUE | `url` | deduplicación |
| `idx_fecha` | `fecha` | consultas por rango temporal |
| `idx_clasificacion` | `clasificacion` | queries F3/F5 |
| `idx_fuente` | `fuente` | consultas por medio |
| `idx_departamento` | `departamento` | consultas geográficas |
| `idx_victimas_gin` | `victimas` USING GIN | búsqueda en JSONB (F5/F6) |
| ~~`idx_noticias_embedding_hnsw`~~ | ~~`embedding` USING HNSW~~ | eliminado en la migración `0011` (`eliminar-embedding-por-nota`); el índice ANN vive en `noticia_fragmentos` |

---

## ORM — SQLAlchemy

```python
# storage/models.py
from sqlalchemy import (
    Column, BigInteger, String, Text, Date, DateTime, Float,
    Boolean, Enum as SAEnum, func
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase
from pgvector.sqlalchemy import Vector

class Base(DeclarativeBase):
    pass

class Noticia(Base):
    __tablename__ = "noticias"

    # Identidad
    id              = Column(BigInteger, primary_key=True, autoincrement=True)
    url             = Column(String(512), unique=True, nullable=False, index=True)
    fuente          = Column(String(100), nullable=False, index=True)

    # Contenido (F2)
    titulo          = Column(String(512), nullable=False)
    contenido       = Column(Text, nullable=False)
    contenido_crudo = Column(Text, nullable=True)
    fecha           = Column(Date, nullable=False, index=True)
    fecha_scraping  = Column(DateTime(timezone=True), server_default=func.now())

    # Clasificación (F3)
    clasificacion        = Column(
        SAEnum('femicidio', 'tentativa', 'irrelevante', 'sin_clasificar',
               name='clasificacion_enum'),
        nullable=False, default='sin_clasificar', index=True
    )
    score_clasificacion  = Column(Float, nullable=True)

    # Entidades NER (F3) — JSONB validado por Pydantic
    victimas   = Column(JSONB, nullable=True)
    agresores  = Column(JSONB, nullable=True)
    lugares    = Column(JSONB, nullable=True)

    # Contexto femicida (F3)
    contexto_femicida  = Column(
        SAEnum('intimo_familiar', 'sexual', 'criminalidad_organizada',
               'travesticidio', 'otro', 'sin_clasificar',
               name='contexto_femicida_enum'),
        nullable=False, default='sin_clasificar'
    )
    vinculo            = Column(String(100), nullable=True)
    modalidad          = Column(String(100), nullable=True)
    lugar_tipo         = Column(String(100), nullable=True)
    departamento       = Column(String(100), nullable=True, index=True)
    municipio          = Column(String(100), nullable=True)
    denuncias_previas  = Column(Boolean, nullable=True)
    estado_judicial    = Column(
        SAEnum('en_investigacion', 'imputado', 'procesado',
               'condenado', 'sobreseido', 'sin_dato',
               name='estado_judicial_enum'),
        nullable=False, default='sin_dato'
    )

    # Interseccionalidad (F3)
    victima_menor        = Column(Boolean, nullable=True)
    victima_adulta_mayor = Column(Boolean, nullable=True)
    victima_trans        = Column(Boolean, nullable=True)
    victima_migrante     = Column(Boolean, nullable=True)
    victima_pueblo_orig  = Column(Boolean, nullable=True)
    victima_discapacidad = Column(Boolean, nullable=True)

    # Estado de indexado. `embedding` (vector único) se eliminó en la migración 0011:
    # los vectores viven en `noticia_fragmentos` (ver `openspec/specs/storage/spec.md`).
    embedding_model = Column(String(100), nullable=True)
    embedding_at    = Column(DateTime(timezone=True), nullable=True)
```

---

## Repository Interface

```python
# storage/repository.py
from enum import Enum

class GuardarResult(str, Enum):
    GUARDADA   = "guardada"
    DUPLICADA  = "duplicada"
    INVALIDA   = "invalida"

class NoticiaRepository:

    # --- F2: ingesta ---
    def existe(self, url: str) -> bool: ...
    def guardar(self, articulo: RawArticle) -> tuple[GuardarResult, Noticia | None]: ...

    # --- F3: clasificación NLP ---
    def sin_clasificar(self) -> Iterator[Noticia]: ...   # generator para no cargar todo en memoria
    def actualizar_clasificacion(self, id: int, clasificacion: str, score: float) -> None: ...
    def actualizar_entidades(self, id: int,
                              victimas: list[Victima],
                              agresores: list[Agresor],
                              lugares: list[Lugar]) -> None: ...
    def actualizar_contexto_ufem(self, id: int, **campos) -> None: ...

    # --- F4: embeddings ---
    def pendientes_de_embedding(self, include_unclassified: bool = False) -> Iterator[Noticia]: ...
    def guardar_fragmentos(self, id: int, fragmentos: list[tuple[str, list[float]]], model: str) -> None: ...
    def buscar_por_similitud(self, query_vec: list[float], top_k: int = 5, filtros: dict | None = None) -> list[tuple[Noticia, float]]: ...

    # --- F5/F6: consultas RAG y MCP ---
    def por_fuente(self, fuente: str) -> list[Noticia]: ...
    def por_departamento(self, departamento: str) -> list[Noticia]: ...
    def por_rango_fechas(self, desde: date, hasta: date) -> list[Noticia]: ...
    def femicidios_confirmados(self) -> list[Noticia]: ...
    def buscar_texto(self, termino: str) -> list[Noticia]: ...
```

> El retorno de `guardar()` es explícito:
> `(GUARDADA, Noticia)` · `(DUPLICADA, None)` · `(INVALIDA, None)`
> Permite logging preciso y métricas sin ambigüedad.

---

## Migraciones — Alembic

```
alembic/
├── env.py                  # config de conexión — lee DB_URL de femiscraper.config
├── script.py.mako
└── versions/
    ├── 0001_initial.py     # tabla noticias + enums + índices
    ├── 0002_pgvector.py    # extensión vector + columnas embedding; drop chroma_id y embeddings_ok
    └── 0003_hnsw_index.py  # índice HNSW sobre embedding con vector_cosine_ops
```

**Flujo de migraciones:**

```bash
# Generar migración auto-detectando cambios en models.py
uv run alembic revision --autogenerate -m "add_something"

# Aplicar migraciones pendientes
uv run alembic upgrade head

# Rollback una versión
uv run alembic downgrade -1

# Ver estado actual
uv run alembic current
```

**Regla:** nunca editar modelos en `models.py` sin generar la migración correspondiente.
El comando de setup (`make db-setup`) corre `alembic upgrade head` — no usa `Base.metadata.create_all()`.

---

## Database Setup

```python
# storage/db.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from femiscraper.config import settings

engine = create_engine(
    settings.DB_URL,
    echo=settings.LOG_LEVEL == "DEBUG",
    pool_pre_ping=True,   # valida conexión antes de usarla
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

def get_session():
    with SessionLocal() as session:
        yield session
```

**Inicialización (hecha por Alembic, no por la app):**

```bash
# Primera vez
docker compose up -d postgres
uv run alembic upgrade head
```

---

## Requirements (EARS)

**REQ-STR-01**
WHEN `NoticiaRepository.guardar()` recibe un `RawArticle`,
the system SHALL verificar la existencia de `url` antes de insertar.
IF la URL ya existe, the system SHALL retornar `(GuardarResult.DUPLICADA, None)` sin lanzar excepción.

**REQ-STR-02**
WHEN se persiste una `Noticia` por primera vez,
the system SHALL asignar `clasificacion = "sin_clasificar"` y `embedding = NULL`.

**REQ-STR-03**
WHEN el schema de `Noticia` cambia,
the system SHALL requerir una nueva migración Alembic
AND `Base.metadata.create_all()` NO debe usarse fuera de los tests de aislamiento.

**REQ-STR-04**
WHEN `sin_clasificar()` es llamado,
the system SHALL retornar un iterator de noticias con `clasificacion = "sin_clasificar"`
(no una lista — para evitar cargar cientos de miles de registros en memoria).

**REQ-STR-05**
WHEN `pendientes_de_embedding()` es llamado,
the system SHALL retornar noticias con `embedding IS NULL`
AND `clasificacion IN ("femicidio", "tentativa")` por defecto,
OR también `clasificacion = "sin_clasificar"` si `include_unclassified=True`.
Las noticias con `clasificacion = "irrelevante"` SHALL NO retornarse en ningún caso.

**REQ-STR-06**
WHEN `femicidios_confirmados()` es llamado,
the system SHALL retornar noticias con `clasificacion IN ("femicidio", "tentativa")`.

**REQ-STR-07**
WHEN se persiste un valor en `victimas`, `agresores` o `lugares`,
the system SHALL validarlo contra el schema Pydantic correspondiente
AND rechazarlo con `GuardarResult.INVALIDA` si no cumple.

**REQ-STR-08: Alembic env configurado para leer DB_URL de settings**
`alembic/env.py` SHALL importar `femiscraper.config.settings` y usar `settings.DB_URL`
como `sqlalchemy.url` para todas las operaciones de migración (online y offline mode).
El archivo `alembic.ini` NO SHALL contener ninguna URL de base de datos.

- WHEN se ejecuta `uv run alembic upgrade head` con `.env` presente
- THEN Alembic se conecta a la URL declarada en `settings.DB_URL`
- AND no requiere modificar `alembic.ini`

**REQ-STR-09: Migración inicial crea enums antes de la tabla**
`0001_initial.py` SHALL crear los tres tipos enum nativos de Postgres
(`clasificacion_enum`, `contexto_femicida_enum`, `estado_judicial_enum`)
con `op.execute("CREATE TYPE ...")` BEFORE crear la tabla `noticias`.
El `downgrade()` SHALL eliminar la tabla y los tres tipos en orden inverso.

- WHEN se ejecuta `alembic upgrade head` contra una base de datos vacía
- THEN la tabla `noticias` existe con todas las columnas del spec
- AND los tres enums existen como tipos nativos de Postgres
- AND los siete índices declarados en este spec existen

- WHEN se ejecuta `alembic downgrade -1` después de aplicar `0001_initial`
- THEN la tabla `noticias` no existe
- AND los tres tipos enum no existen

**REQ-STR-10: NoticiaRepository recibe Session por constructor**
`NoticiaRepository.__init__` SHALL aceptar un parámetro `session: Session` de SQLAlchemy.
El repository NO SHALL crear ni cerrar sesiones internamente.

- WHEN un test pasa una sesión de test al constructor de `NoticiaRepository`
- THEN todas las operaciones del repository usan esa sesión
- AND el test puede hacer rollback de la transacción sin efectos secundarios

**REQ-STR-11: conftest.py provee fixtures de Postgres real**
`tests/conftest.py` SHALL proveer al menos:
- Un fixture `db_session` de scope `function` que entregue una `Session` de SQLAlchemy
  conectada a una instancia Postgres temporal (via `pytest-postgresql` o service container).
- Un fixture `make_raw_article` (factory) que construya `RawArticle` con valores válidos por defecto,
  permitiendo sobreescribir campos individuales por keyword argument.

- WHEN un test usa el fixture `db_session`
- THEN recibe una `Session` conectada a una instancia Postgres (no SQLite, no mock)
- AND el schema de `noticias` existe en esa instancia

- WHEN un test llama `make_raw_article()` sin argumentos
- THEN recibe un `RawArticle` con `url`, `titulo`, `contenido`, `fecha` y `fuente` no nulos
- AND `fecha >= date(2025, 1, 1)` (no viola `FECHA_LIMITE`)

**REQ-STR-12: Tabla `noticias` expone columnas de embedding (pgvector)**
La tabla `noticias` SHALL incluir las columnas `embedding vector(768)` (NULLABLE, default NULL), `embedding_model VARCHAR(100)` (NULLABLE, default NULL) y `embedding_at TIMESTAMPTZ` (NULLABLE, default NULL).
La tabla `noticias` SHALL NO incluir `chroma_id` ni `embeddings_ok`. Estas SHALL ser eliminadas en `0002_pgvector.py` con sus correspondientes `op.drop_column` y restauradas en el `downgrade()`.

- WHEN se aplica `alembic upgrade head` sobre una BD con `0001_initial` aplicada
- THEN la tabla `noticias` contiene `embedding`, `embedding_model`, `embedding_at`
- AND NO contiene `chroma_id` ni `embeddings_ok`
- AND la extensión `vector` está instalada en la BD

- WHEN se aplica `alembic downgrade -1` sobre una BD con `0002_pgvector` aplicada
- THEN la tabla `noticias` recupera `chroma_id` (VARCHAR(100), nullable) y `embeddings_ok` (BOOLEAN, NOT NULL default false)
- AND NO contiene `embedding`, `embedding_model`, `embedding_at`

- WHEN se persiste una `Noticia` por primera vez vía `repository.guardar()`
- THEN `noticia.embedding IS NULL` AND `noticia.embedding_model IS NULL` AND `noticia.embedding_at IS NULL`

**REQ-STR-13: NoticiaRepository expone iterador de noticias pendientes de embedding**
`NoticiaRepository` SHALL exponer `pendientes_de_embedding(include_unclassified: bool = False) -> Iterator[Noticia]` que rinda noticias con `embedding IS NULL`, filtradas por clasificación: default (`include_unclassified=False`) retorna `clasificacion IN ('femicidio', 'tentativa')`; con `include_unclassified=True` agrega también `clasificacion = 'sin_clasificar'`. Las noticias con `clasificacion = 'irrelevante'` SHALL NO retornarse en ningún caso. El resultado SHALL ordenarse por `fecha DESC`.

- WHEN la BD tiene 100 noticias `femicidio` sin embedding, 50 `irrelevante` sin embedding, 20 `sin_clasificar` sin embedding y se itera `repo.pendientes_de_embedding()`
- THEN se reciben exactamente 100 noticias y todas tienen `clasificacion='femicidio'`

- WHEN el mismo escenario y se itera `repo.pendientes_de_embedding(include_unclassified=True)`
- THEN se reciben 120 noticias (100 femicidio + 20 sin_clasificar; las 50 irrelevantes siguen excluidas)

- WHEN la BD tiene 100 noticias `femicidio`, de las cuales 30 ya tienen `embedding IS NOT NULL` y se itera `repo.pendientes_de_embedding()`
- THEN se reciben exactamente 70 noticias y todas tienen `embedding IS NULL`

- WHEN se itera `repo.pendientes_de_embedding()` sobre una BD con noticias de varias fechas
- THEN las noticias se entregan en orden `fecha DESC` (más reciente primero)

**REQ-STR-14: NoticiaRepository persiste embedding con auditoría** — *Reemplazado por `guardar_fragmentos` (`openspec/specs/storage/spec.md`); `guardar_embedding` se eliminó en `eliminar-embedding-por-nota`.*
`NoticiaRepository` SHALL exponer `guardar_embedding(id: int, vector: list[float], model: str) -> None` que actualice los campos `embedding`, `embedding_model` y `embedding_at` en una sola transacción. Si la longitud del vector difiere de `settings.EMBEDDING_DIM`, SHALL fallar con error claro sin modificar la fila.

- WHEN se llama `repo.guardar_embedding(noticia.id, [0.1, 0.2, ...], "intfloat/multilingual-e5-base")`
- THEN la fila queda con `embedding` igual al vector pasado, `embedding_model = "intfloat/multilingual-e5-base"` y `embedding_at` posterior al inicio de la llamada

- WHEN una noticia ya tiene embedding con `modelo_A` y se llama `repo.guardar_embedding(noticia.id, nuevo_vector, "modelo_B")`
- THEN la fila queda con `embedding=nuevo_vector`, `embedding_model="modelo_B"`, `embedding_at` actualizado

- WHEN se llama `repo.guardar_embedding(id, vector, model)` con longitud de vector distinta a `settings.EMBEDDING_DIM`
- THEN la operación falla con error claro indicando el mismatch de dimensiones AND la fila no se modifica

**REQ-STR-15: NoticiaRepository busca por similitud coseno con filtros opcionales** — *La búsqueda es sobre `noticia_fragmentos`; ver «buscar_por_similitud devuelve notas puntuadas por su mejor fragmento» en `openspec/specs/storage/spec.md`.*
`NoticiaRepository` SHALL exponer `buscar_por_similitud(query_vec: list[float], top_k: int = 5, filtros: dict | None = None) -> list[tuple[Noticia, float]]` que retorne los top-k vecinos por distancia coseno ascendente, con filtros opcionales aplicados como condiciones AND. Claves soportadas en `filtros`: `clasificacion: str`, `fuente: str`, `fecha_desde: date`, `fecha_hasta: date`. Noticias con `embedding IS NULL` SHALL ser excluidas.

- WHEN la BD tiene 100 noticias con embedding y se llama `repo.buscar_por_similitud(query_vec, top_k=5)`
- THEN se retornan exactamente 5 tuplas `(Noticia, distancia)` con distancias en orden ascendente

- WHEN se llama `repo.buscar_por_similitud(query_vec, top_k=5, filtros={"clasificacion": "femicidio"})`
- THEN todas las noticias retornadas tienen `clasificacion='femicidio'`

- WHEN se llama `repo.buscar_por_similitud(query_vec, top_k=10, filtros={"fecha_desde": date(2025,6,1), "fecha_hasta": date(2025,12,31)})`
- THEN todas las noticias retornadas tienen `fecha` dentro del rango cerrado `[2025-06-01, 2025-12-31]`

- WHEN la BD tiene 30 noticias con embedding y 70 sin embedding y se llama `repo.buscar_por_similitud(query_vec, top_k=50)`
- THEN se retornan a lo sumo 30 tuplas y ninguna corresponde a una noticia con `embedding IS NULL`

- WHEN la BD tiene 10 noticias con embedding y se llama `repo.buscar_por_similitud(query_vec, top_k=50)`
- THEN se retornan exactamente 10 tuplas (no levanta excepción)

**REQ-STR-16: Índice HNSW sobre la columna embedding** — *Eliminado junto con la columna en la migración `0011`.*
El sistema SHALL incluir una migración Alembic `0003_hnsw_index.py` que cree el índice `idx_noticias_embedding_hnsw` con:
- Algoritmo: HNSW.
- Operador: `vector_cosine_ops` (distancia coseno).
- Parámetros: `m = 16`, `ef_construction = 64`.

El `downgrade()` SHALL hacer `DROP INDEX` del mismo nombre.

- WHEN se aplica `alembic upgrade head` con la migración `0003_hnsw_index.py` pendiente
- THEN el índice `idx_noticias_embedding_hnsw` existe sobre la tabla `noticias`
- AND usa el algoritmo HNSW con el operador `vector_cosine_ops`

- WHEN se aplica `alembic downgrade -1` con `0003_hnsw_index` ya aplicada
- THEN el índice `idx_noticias_embedding_hnsw` no existe
- AND la columna `embedding` y los datos en ella permanecen intactos

- WHEN se aplica la migración sobre una tabla `noticias` con 0 vectores
- THEN el índice se crea sin error (aunque su utilidad sea nula hasta poblar)
- AND queries posteriores con `buscar_por_similitud` funcionan correctamente

---

## Scenarios de validación

**SCENARIO-01: Persistencia básica**
GIVEN un `RawArticle` válido con URL única
WHEN se llama `guardar(articulo)`
THEN retorna `(GuardarResult.GUARDADA, noticia)`
AND `noticia.clasificacion == "sin_clasificar"`
AND `noticia.embedding IS NULL`.

**SCENARIO-02: Idempotencia (duplicado)**
GIVEN una URL ya persistida
WHEN se llama `guardar()` con la misma URL
THEN retorna `(GuardarResult.DUPLICADA, None)`
AND el conteo de registros no cambia.

**SCENARIO-03: Pipeline incremental F3**
GIVEN 200 noticias en la DB, 50 ya clasificadas
WHEN F3 llama `sin_clasificar()` y las itera
THEN recibe exactamente 150 registros.

**SCENARIO-04: Pipeline incremental F4**
GIVEN 100 noticias clasificadas como femicidio/tentativa, 30 como irrelevante
WHEN F4 llama `pendientes_de_embedding()`
THEN recibe exactamente 100 registros (irrelevantes excluidas).

**SCENARIO-05: Migración Alembic**
GIVEN un schema con una columna nueva agregada a `Noticia`
WHEN se ejecuta `alembic revision --autogenerate`
THEN se genera un archivo en `alembic/versions/` con el DDL correcto.

**SCENARIO-06: Validación Pydantic**
GIVEN un `victimas` con forma inválida (`[{"foo": "bar"}]`)
WHEN se llama `actualizar_entidades()`
THEN levanta `ValidationError` de Pydantic antes de tocar la DB.

---

## Out of scope

- SQLite (fue descartado — usamos Postgres también en dev)
- Backups automatizados (se resuelven por infra, post-TF)
- ChromaDB — descartado; el almacenamiento vectorial se realiza directamente en Postgres con pgvector
- Replicación / alta disponibilidad

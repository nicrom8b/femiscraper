# Spec: Storage — Persistencia y Acceso a Datos

**Capacidad:** `storage`
**Fase TF:** F2 (modelo base) → F3 (campos NLP/UFEM) → F4 (embedding)
**Estado:** base — validado con co-directora 2026-04-18
**Última actualización:** 2026-04-18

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
| `chroma_id` | VARCHAR(100) | SÍ | NULL | F4 |
| `embeddings_ok` | BOOLEAN | NO | `false` | F4 |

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

    # Embedding (F4)
    chroma_id     = Column(String(100), nullable=True)
    embeddings_ok = Column(Boolean, nullable=False, default=False)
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
    def sin_embedding(self) -> Iterator[Noticia]: ...
    def marcar_embedding_ok(self, id: int, chroma_id: str) -> None: ...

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
    └── 0001_initial.py     # tabla noticias + enums + índices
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
the system SHALL asignar `clasificacion = "sin_clasificar"` y `embeddings_ok = False`.

**REQ-STR-03**
WHEN el schema de `Noticia` cambia,
the system SHALL requerir una nueva migración Alembic
AND `Base.metadata.create_all()` NO debe usarse fuera de los tests de aislamiento.

**REQ-STR-04**
WHEN `sin_clasificar()` es llamado,
the system SHALL retornar un iterator de noticias con `clasificacion = "sin_clasificar"`
(no una lista — para evitar cargar cientos de miles de registros en memoria).

**REQ-STR-05**
WHEN `sin_embedding()` es llamado,
the system SHALL retornar noticias con `embeddings_ok = False`
AND `clasificacion != "irrelevante"`.

**REQ-STR-06**
WHEN `femicidios_confirmados()` es llamado,
the system SHALL retornar noticias con `clasificacion IN ("femicidio", "tentativa")`.

**REQ-STR-07**
WHEN se persiste un valor en `victimas`, `agresores` o `lugares`,
the system SHALL validarlo contra el schema Pydantic correspondiente
AND rechazarlo con `GuardarResult.INVALIDA` si no cumple.

---

## Scenarios de validación

**SCENARIO-01: Persistencia básica**
GIVEN un `RawArticle` válido con URL única
WHEN se llama `guardar(articulo)`
THEN retorna `(GuardarResult.GUARDADA, noticia)`
AND `noticia.clasificacion == "sin_clasificar"`
AND `noticia.embeddings_ok == False`.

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
WHEN F4 llama `sin_embedding()`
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
- ChromaDB — la base vectorial es externa; esta spec solo registra `chroma_id` como referencia
- Replicación / alta disponibilidad

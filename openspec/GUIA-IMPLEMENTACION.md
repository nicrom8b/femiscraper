# Guía de implementación — femiscraper

**Stack:** Python 3.13 + uv + Docker + PostgreSQL 16 + Alembic + pytest + OpenSpec
**Última actualización:** 2026-04-18

---

## Notas previas

### OpenSpec — Core vs Expanded Mode

La guía usa los comandos **Core** de OpenSpec (`propose`, `apply`, `archive`)
que funcionan sin configuración extra.

Si preferís granularidad fina (`/opsx:new`, `/opsx:ff`, `/opsx:verify`, `/opsx:sync`),
necesitás habilitar **Expanded Mode** — consultar el CLI de OpenSpec después de `openspec init`:
```bash
openspec --help
# buscar el flag/comando para habilitar expanded mode
```

### Criterio de uso de Docker

- **Desarrollo diario:** Postgres en Docker, código Python con `uv run` en el host (iteración rápida)
- **Validación pre-archive:** correr el contenedor de la app para verificar que el build funciona
- **Producción:** todo en Docker

---

## 0. Setup del repo (una vez)

### 0.1 — Crear repo

```bash
# Crear el directorio e inicializar DESDE FUERA (uv crea el dir él solo)
cd ~/unju                       # o donde vayas a guardar el repo
uv init femiscraper --python 3.13
cd femiscraper
git init

# uv genera un layout estándar — ajustar:
rm -f hello.py          # si lo creó
```

> [!note] Por qué no `uv init --name femiscraper` desde dentro del dir
> Si primero hacés `mkdir femiscraper && cd femiscraper` y después
> `uv init --name femiscraper`, uv detecta conflicto de nombre y crea
> una subcarpeta extra `femiscraper/femiscraper/`. La forma segura es
> dejar que uv cree el directorio él solo con `uv init femiscraper`.

### 0.2 — Copiar specs y references del vault al repo

```bash
# Desde dentro de ~/unju/femiscraper/
cp -r ~/Documents/mordor/"01 - Projects/Fases TF/openspec" ./openspec
```

Esto trae:
- `openspec/specs/scraping.md` — spec del módulo scraper
- `openspec/specs/storage.md` — spec de modelos y repositorio
- `openspec/references/crashscraper-patterns.md` — referencia HTML por medio
- `openspec/GUIA-IMPLEMENTACION.md` — esta guía (sí, copia de sí misma)
- `openspec/config.yaml` — metadata del proyecto

> El directorio `openspec/` se commitea al repo para que Claude Code
> pueda leerlo con `CLAUDE.md` y las specs viajen con el código.

### 0.3 — Estructura de carpetas

```bash
mkdir -p femiscraper/{scrapers,storage,pipeline}
mkdir -p tests/{scrapers,fixtures/html}
mkdir -p alembic/versions

touch femiscraper/__init__.py \
      femiscraper/scrapers/__init__.py \
      femiscraper/storage/__init__.py \
      femiscraper/pipeline/__init__.py \
      tests/__init__.py \
      tests/conftest.py
```

### 0.4 — Instalar dependencias

```bash
uv add requests beautifulsoup4 sqlalchemy "psycopg[binary]" alembic \
       pydantic pydantic-settings loguru python-dateutil dateparser

uv add --dev pytest pytest-postgresql responses ruff
```

### 0.5 — Crear archivos raíz

**`.dockerignore`** (crítico — sin esto el build es lentísimo y filtra secretos)
```
.git
.github
.venv
__pycache__
*.pyc
*.pyo
.pytest_cache
.ruff_cache
.DS_Store
.env
.env.*
!.env.example
*.db
*.sqlite
docs
tests/fixtures/html
openspec/changes
```

**`.gitignore`**
```
.env
*.db
*.sqlite
__pycache__/
*.pyc
.venv/
.pytest_cache/
.ruff_cache/
.DS_Store
/data/
```

**`.env.example`** (commitear este, no `.env`)
```bash
# Temporalidad
FECHA_LIMITE=2025-01-01

# Base de datos — siempre PostgreSQL (dev vía docker-compose)
# Desde el host (uv run):
DB_URL=postgresql://femiscraper:femiscraper@localhost:5432/femiscraper
# Desde dentro de un contenedor en docker-compose:
# DB_URL=postgresql://femiscraper:femiscraper@postgres:5432/femiscraper

# Scraping
LOG_LEVEL=INFO
DELAY_ARTICULO=2.0
DELAY_PAGINA=3.0
```

**`Dockerfile`**
```dockerfile
FROM python:3.13-slim AS base

# uv desde imagen oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Layer de deps (cacheable)
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev

# Código
COPY femiscraper ./femiscraper
COPY alembic.ini ./
COPY alembic ./alembic

ENTRYPOINT ["uv", "run"]
CMD ["python", "-m", "femiscraper.main", "--help"]
```

**`docker-compose.yml`**
```yaml
services:

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: femiscraper
      POSTGRES_USER: femiscraper
      POSTGRES_PASSWORD: femiscraper
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U femiscraper"]
      interval: 5s
      timeout: 5s
      retries: 10

  app:
    build: .
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
    volumes:
      - ./femiscraper:/app/femiscraper    # hot reload en dev
      - ./alembic:/app/alembic
    command: ["python", "-m", "femiscraper.main", "scrape", "--all"]
    profiles: ["app"]    # no se levanta por default — solo cuando se pide

volumes:
  postgres_data:
```

### 0.6 — Copiar .env

```bash
cp .env.example .env
# Editar .env si querés valores distintos (normalmente no hace falta)
```

### 0.7 — CLAUDE.md (crítico para Claude Code)

```bash
cat > CLAUDE.md << 'EOF'
# femiscraper

Prototipo de sistema RAG+MCP para extracción de noticias sobre femicidios en Jujuy.

**Trabajo Final** — Ingeniería Informática, UNJu.
- Alumno: Jorge Justino Riera (LU 5575)
- Director: Dr. José Federico Medrano
- Co-directora: Dra. Carina Elizabeth Gomez
- Período: abril–julio 2026
- Basado en la tesis doctoral Gómez (2023) — metodología de contra-datos

## Specs del proyecto (leer antes de cualquier tarea)

- `openspec/specs/scraping.md` — contratos, interfaces, requisitos EARS
- `openspec/specs/storage.md` — modelo Noticia, Repository, Alembic
- `openspec/references/crashscraper-patterns.md` — patrones HTML ya documentados
- `openspec/GUIA-IMPLEMENTACION.md` — secuencia de changes

## Stack

- Python 3.13 · uv · Docker · PostgreSQL 16 · Alembic · pytest · OpenSpec
- No usamos SQLite (ni en dev) — Postgres siempre, para dev/prod parity

## Decisiones clave

- Sección **policiales** para todos los medios (criterio unificado, validado co-directora)
- Deduplicación por URL exacta — conservar múltiples artículos del mismo hecho
- `FECHA_LIMITE = 2025-01-01` (inyectable por constructor en cada scraper)
- `scrape()` es un **generator** (yield), nunca acumula en lista
- Los nombres de víctimas **SE EXPONEN** — principio contra-datos (D'Ignazio / Gómez 2023 p.69)
- `Repository.guardar()` retorna `tuple[GuardarResult, Noticia | None]`
- Cambios de schema → siempre vía migración Alembic, nunca `create_all()`

## Medios con referencia HTML (crashscraper-patterns.md)

El Tribuno · Somos Jujuy · Jujuy al Momento · El Submarino · Pregón · Todo Jujuy
⚠️ Verificar que los dominios y estructura HTML siguen siendo los mismos (change validate-sources)

## Medios sin referencia (implementar desde cero)

Portal del Norte · Jujuy Noticias · Qué Pasa Jujuy · Jujuy al Día (⚠️ User-Agent browser obligatorio)

## Workflow OpenSpec

Cada feature: `/opsx:propose "<feature>"` → revisar → `/opsx:apply` → `/opsx:archive`.
Ver `openspec/GUIA-IMPLEMENTACION.md` para la secuencia completa de 13 changes.
EOF
```

### 0.8 — Inicializar OpenSpec

```bash
npm install -g @fission-ai/openspec@latest
openspec init
# Nota: esto puede modificar/reemplazar config.yaml.
# Si lo hace, mergear lo necesario del vault manualmente.
```

### 0.9 — Setup Postgres + Alembic

```bash
# Levantar postgres
docker compose up -d postgres

# Esperar healthcheck
docker compose ps   # hasta ver "healthy"

# Inicializar Alembic
uv run alembic init alembic
# Editar alembic/env.py para leer DB_URL de femiscraper.config
# (el agente lo hace en change add-core-infrastructure)
```

### 0.10 — Commit inicial

```bash
git add .
git commit -m "chore: repo init + openspec specs + docker + CLAUDE.md"
```

---

## 1. Change `validate-sources` (primer change — antes de cualquier scraper)

**Por qué primero:** la referencia de crashscraper usa dominios y URLs que pueden haber cambiado.
Antes de escribir código de parsing hay que confirmar qué está vivo y qué HTML tiene hoy.

**Change:** `validate-sources`
**Output esperado:**
- Script `scripts/validate_sources.py` que hace GET a las 10 URLs con User-Agent browser
- Para cada medio: HTTP status, tamaño de respuesta, primer link de artículo detectado
- Un HTML snapshot por medio guardado en `tests/fixtures/html/<fuente>/listado.html`
- Reporte en `docs/validacion-fuentes-2026-04-18.md` con:
  - URL confirmada vs URL del spec
  - Si el patrón de crashscraper-patterns.md sigue aplicando
  - Qué medios hay que reimplementar desde cero

```bash
/opsx:propose "validate-sources: verificar que las 10 URLs de policiales responden, capturar snapshots HTML y documentar si los patrones de crashscraper-patterns.md siguen aplicando. Generar script scripts/validate_sources.py y reporte en docs/."
# → revisar proposal + specs antes de apply
/opsx:apply
/opsx:archive
```

**Criterio de éxito:** reporte en `docs/` con la matriz medio × estado × patrón-aplica.

---

## 2. Change `add-core-infrastructure`

**Archivos:**
- `femiscraper/config.py` — Pydantic Settings
- `femiscraper/storage/models.py` — `Noticia` ORM
- `femiscraper/storage/schemas.py` — Pydantic schemas para JSONB
- `femiscraper/storage/repository.py` — `NoticiaRepository` + `GuardarResult`
- `femiscraper/storage/db.py` — engine + session
- `femiscraper/scrapers/base.py` — `BaseScraper` + `RawArticle`
- `alembic/env.py` — configurado para leer `DB_URL` de settings
- `alembic/versions/0001_initial.py` — migración inicial (tabla + enums + índices)
- `tests/conftest.py` — fixtures de pytest (sesión DB, factory de `RawArticle`)
- `tests/storage/test_repository.py` — tests de `guardar/existe`

```bash
/opsx:propose "add-core-infrastructure: config, models, repository con GuardarResult, base scraper injectable, Alembic inicial, tests básicos"
/opsx:apply
/opsx:archive
```

**Validar:**
```bash
# Aplicar migración
uv run alembic upgrade head

# Correr tests
uv run pytest tests/storage/ -v

# Confirmar schema en la DB
docker compose exec postgres psql -U femiscraper -d femiscraper -c "\d noticias"
```

---

## 3. Scrapers — orden por certeza, no por patrón teórico

> **Nuevo criterio (después del análisis crítico):**
> el orden depende de qué URLs quedaron **confirmadas** en el change `validate-sources`.
> Los patrones de crashscraper pueden no aplicar a las URLs nuevas.

El orden a continuación es tentativo — **ajustar según resultado de `validate-sources`**.

### 3.1 — Scrapers con patrón confirmado

Para cada medio donde `validate-sources` confirmó que el patrón de
`crashscraper-patterns.md` sigue aplicando:

```bash
/opsx:propose "add-<fuente>-scraper: implementar scraper usando el patrón de crashscraper-patterns.md, con tests unitarios (fixture HTML) y test de integración"
/opsx:apply
/opsx:archive
```

**Validar cada uno:**
```bash
uv run pytest tests/scrapers/test_<fuente>.py -v
uv run python -m femiscraper.main scrape --fuente <fuente> --limit 10
```

### 3.2 — Scrapers sin patrón previo

Portal del Norte, Jujuy Noticias, Qué Pasa Jujuy, Jujuy al Día
(y cualquier medio donde `validate-sources` dio que el patrón cambió):

```bash
# Primero explorar el HTML snapshot
/opsx:propose "add-<fuente>-scraper: analizar tests/fixtures/html/<fuente>/listado.html y un artículo de muestra, implementar scraper nuevo con tests"
# → revisar proposal antes de apply — Claude debe describir la estrategia de parsing en design.md
/opsx:apply
/opsx:archive
```

### 3.3 — Caso especial: Jujuy al Día

Requiere User-Agent browser. El `BaseScraper` ya lo soporta vía constructor.
El scraper debe instanciarse con el UA de Chrome desktop.

---

## 4. Change `add-scraper-runner`

**Archivos:** `scrapers/runner.py`, `pipeline/cleaner.py`, `pipeline/normalizer.py`, `main.py`

```bash
/opsx:propose "add-scraper-runner: ScraperRunner que orquesta los 10 scrapers, pipeline de clean+normalize, CLI main.py con comandos scrape/stats"
/opsx:apply
/opsx:archive
```

**Validar:**
```bash
# Un solo medio
uv run python -m femiscraper.main scrape --fuente somosjujuy

# Todos
uv run python -m femiscraper.main scrape --all

# Deduplicación
uv run python -m femiscraper.main scrape --fuente somosjujuy   # segunda vez
# → stats.duplicados > 0, stats.guardados == 0

# Stats generales
uv run python -m femiscraper.main stats
```

---

## 5. Validación final F2

```bash
# Correr suite completa de tests
uv run pytest -v

# Validación de los 6 scenarios de scraping.md
uv run python -m femiscraper.main validate-f2

# Manual — cantidad por medio
docker compose exec postgres psql -U femiscraper -d femiscraper -c "
  SELECT fuente, COUNT(*) AS total, MIN(fecha) AS oldest, MAX(fecha) AS newest
  FROM noticias GROUP BY fuente ORDER BY total DESC;
"

# Manual — sin noticias pre-2025
docker compose exec postgres psql -U femiscraper -d femiscraper -c "
  SELECT COUNT(*) FROM noticias WHERE fecha < '2025-01-01';
"
# → debe ser 0

# Manual — sin campos críticos vacíos
docker compose exec postgres psql -U femiscraper -d femiscraper -c "
  SELECT
    COUNT(*) FILTER (WHERE titulo = '')     AS sin_titulo,
    COUNT(*) FILTER (WHERE contenido = '')  AS sin_contenido,
    COUNT(*) FILTER (WHERE fecha IS NULL)   AS sin_fecha
  FROM noticias;
"
```

---

## Resumen de changes

| # | Change | Qué hace | Complejidad |
|---|---|---|---|
| 1 | `validate-sources` | valida URLs + snapshots + reporte | Baja |
| 2 | `add-core-infrastructure` | config, models, repo, base, Alembic, tests | Media |
| 3 | `add-jujuyalmomento-scraper` | ⚠️ depende de validación | Baja-? |
| 4 | `add-somosjujuy-scraper` | ⚠️ depende de validación | Baja-? |
| 5 | `add-eltribuno-scraper` | ⚠️ depende de validación | Baja-? |
| 6 | `add-todojujuy-scraper` | ⚠️ depende de validación | Baja-? |
| 7 | `add-elsubmarino-scraper` | ⚠️ dominio cambió — probable reimpl | Media |
| 8 | `add-pregon-scraper` | AJAX — depende si URL nueva lo mantiene | Alta |
| 9 | `add-portaldelnorte-scraper` | desde cero | ? |
| 10 | `add-jujuynoticias-scraper` | desde cero | ? |
| 11 | `add-quepasajujuy-scraper` | desde cero | ? |
| 12 | `add-jujuyaldia-scraper` | desde cero + UA browser | Media |
| 13 | `add-scraper-runner` | runner, pipeline, CLI main | Media |

**Total: 13 changes — estimado realista: 25–35 horas** (acorde al presupuesto F2 de 30h).

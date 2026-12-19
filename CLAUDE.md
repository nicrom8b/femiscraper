# femiscraper

Prototipo de sistema RAG+MCP para extracción de noticias sobre femicidios en Jujuy.

**Trabajo Final** — Ingeniería Informática, UNJu.
- Alumno: Jorge Justino Riera (LU 5575)
- Director: Dr. José Federico Medrano
- Co-directora: Dra. Carina Elizabeth Gomez
- Inicio: abril de 2026
- Basado en la tesis doctoral Gómez (2023) — metodología de contra-datos

## Specs del proyecto (leer antes de cualquier tarea)

- `openspec/specs/scraping.md` — contratos, interfaces, requisitos EARS
- `openspec/specs/storage.md` — modelo Noticia, Repository, Alembic
- `openspec/specs/cli/spec.md` — subcomandos scrape, stats, sample
- `openspec/specs/dataset-sampling/spec.md` — DatasetSampler, FuenteStats, SampleResult
- Otras specs vigentes: `openspec/specs/{deployment,embedding-pipeline,embeddings,ingest,pipeline,scraper-runner,source-validation}/spec.md`
- `openspec/specs/mcp-server/spec.md` — servidor MCP (sincronizado el 2026-11-22)
- `openspec/specs/{storage,rag-retrieval,rag-eval,llm-extraction,fragmentacion-notas,jurisdiccion-nota,scraping-recuperacion}/spec.md`
  — requisitos sincronizados desde los changes archivados; `storage/spec.md` complementa a `storage.md`
- `ARCHITECTURE.md` — estado real del sistema y del despliegue (verificado 2026-10-12)
- `openspec/references/crashscraper-patterns.md` — patrones HTML documentados

## Stack

- Python 3.13 · uv · Docker · PostgreSQL 16 + pgvector · Alembic · pytest · OpenSpec
- No usamos SQLite (ni en dev) — Postgres siempre, para dev/prod parity
- Imagen Docker: `pgvector/pgvector:pg16` (no `postgres:16-alpine` — necesita la extensión `vector`)
- Verificar extensión: `docker exec femiscraper-postgres-1 psql -U femiscraper -d femiscraper -c "CREATE EXTENSION IF NOT EXISTS vector;"`

## Decisiones clave

- Sección **policiales** para todos los medios (criterio unificado, validado co-directora)
- Deduplicación por URL exacta — conservar múltiples artículos del mismo hecho
- `FECHA_LIMITE = 2025-01-01` (inyectable por constructor en cada scraper)
- `scrape()` es un **generator** (yield), nunca acumula en lista
- Los nombres de víctimas **SE EXPONEN** — principio contra-datos (D'Ignazio / Gómez 2023 p.69)
- `Repository.guardar()` retorna `tuple[GuardarResult, Noticia | None]`
- Cambios de schema → siempre vía migración Alembic, nunca `create_all()`
- `DatasetSampler` default `n=48` — justificado por piso de ~40 ejemplos clase `tentativa` para BERT
- Fuentes con `disponibles < n` se reportan como **INFO** (fuentes chicas), no WARNING — es comportamiento esperado

## Scrapers implementados (10/10)

La ingesta avisa en el resumen (`AVISO …`) si un scraper falla o un medio pasa más días de lo normal sin notas (`femiscraper/vigilancia.py`).

Todos usan `session.verify = False` — los medios tienen certs SSL auto-firmados o cadena inválida.

| Fuente | Estrategia | Quirks |
|---|---|---|
| `eltribuno` | HTML paginado | Fecha desde URL `/YYYY/MM/DD/` |
| `somosjujuy` | HTML paginado | Fecha en JSON-LD |
| `jujuyalmomento` | HTML paginado | Fecha en JSON-LD |
| `elsubmarino` | HTML paginado | Scraping de **2 tags**: `femicidio` + `violencia-de-genero` |
| `pregon` | AJAX (`CalledConsultasExternas.php`) | Headers `X-Requested-With` requeridos; IDs pueden ser negativos. Sin notas propias en la web del 2026-11-06 al 2026-12-09 (el diario pasó a una edición impresa digital para suscriptores); **volvió a publicar el 2026-12-10** y se scrapea normalmente. No hay hueco que recuperar en ese período |
| `todojujuy` | HTML paginado | Fecha en texto español (`"19 de abril de 2026"`) |
| `quepasajujuy` | POST del botón "Ver más" | Fecha en texto español abreviado. User-Agent propio: el sitio da 403 a los de navegador |
| `jujuynoticias` | **WP REST API** | `GET /wp-json/wp/v2/posts?search=policial` |
| `portaldelnorte` | HTML paginado | Dominio: `portaldelnortejujuy.com.ar` (no portaldelnorte.com); fecha desde URL |
| `jujuyaldia` | **WP REST API** | Categoría policiales id=6; 100 posts/request con contenido embebido |

## Cómo trabajar con el proyecto

### Requisito previo

```bash
docker compose up -d postgres   # Postgres en localhost:5432 (bind a 127.0.0.1)
```

> Las credenciales de Postgres **no** se hardcodean en `docker-compose.yml`: se
> leen de `.env` (`POSTGRES_PASSWORD` y `DB_URL`). Ver `.env.example`.

### Primer setup (una vez)

```bash
uv sync                          # instala dependencias
cp .env.example .env             # configuración local (incluye POSTGRES_PASSWORD)
uv run alembic upgrade head      # crea tabla noticias + enums + índices
```

### Desarrollo diario

```bash
# Scraping:
uv run python -m femiscraper.main scrape --fuente somosjujuy
uv run python -m femiscraper.main scrape --all

# Dataset para etiquetado (~398 artículos, 48 por fuente):
uv run python -m femiscraper.main sample --output dataset_labels.csv

# Estadísticas del repositorio:
uv run python -m femiscraper.main stats

# Tests:
# OJO: conftest usa el DB_URL del .env. Nunca correr pytest en el server (es producción).
uv run pytest                    # suite completa
uv run pytest tests/storage/ -v  # solo storage
uv run pytest tests/dataset/ -v  # solo dataset
uv run pytest -m "not slow"      # excluye tests que requieren el modelo e5-base local

# Tests slow/integration de RAG (tests/rag/test_integration.py) requieren
# el modelo intfloat/multilingual-e5-base en /tmp/multilingual-e5-base.
# huggingface_hub (requests/httpx) queda bloqueado por el proxy de red;
# este script descarga los archivos vía curl, que sí pasa:
./scripts/setup_e5_model.sh

# Lint:
uv run ruff check femiscraper/ tests/

# Verificar schema en sync con models.py:
uv run alembic check
```

### Capa 2 (tipo_caso + UFEM) vía LLM

El sub-clasificador ML de `tipo_caso` dio **resultado negativo** (ver
`docs/subclasificador-tipo-caso.md`). La capa 2 usa **DeepSeek V4 Flash vía
OpenCode Go** (mismo modelo del sv-chatbot, ADR-001 del vault; F1 macro 0.928
con el prompt v5 contra las 73 doradas — `docs/capa2-llm.md`). Requiere el extra `[llm]` y la key
en `.env`:

```bash
uv sync --extra llm
cp .env.example .env   # incluye OPENCODE_GO_API_KEY, LLM_MODEL, LLM_BASE_URL
```

```bash
# Contar la cola de relevantes sin tipo_caso:
uv run python -m femiscraper.main extraer --dry-run

# Corrida parcial (persiste tipo_caso + campos UFEM):
uv run python -m femiscraper.main extraer --limit 200

# Corrida completa / sobrescribir manuales (cuidado):
uv run python -m femiscraper.main extraer
uv run python -m femiscraper.main extraer --force

# Devolver a la cola todo lo extraído por el LLM (no toca las 73 manuales):
uv run python -m femiscraper.main extraer --reset-llm --dry-run
uv run python -m femiscraper.main extraer --reset-llm

# Completar la jurisdicción (fuera_de_jujuy) en notas ya extraídas; no toca
# tipo_caso ni UFEM. true = hecho fuera de Jujuy, false = en Jujuy, NULL = sin
# determinar (nunca se trata como "fuera"). Ver docs/capa2-llm.md.
uv run python -m femiscraper.main jurisdiccion --dry-run
uv run python -m femiscraper.main jurisdiccion --limit 20

# Revisión humana de la capa 2 (colas, muestra aleatoria, correcciones,
# indicadores). Las correcciones quedan `manual` y la capa 2 no las pisa sin
# --force. Ver docs/capa2-llm.md § Revisión humana.
uv run python -m femiscraper.main revisar-capa2 cola dudas
uv run python -m femiscraper.main revisar-capa2 corregir --id N --tipo contexto --origen puntual --por jr
uv run python -m femiscraper.main revisar-capa2 indicadores

# Re-evaluar contra las 73 doradas (tras editar data/prompt_ufem.md):
uv run python scripts/evaluar_capa2.py --json /tmp/eval_capa2.json
```

- La key NO se commitea (`.env` gitignored + `SecretStr`).
- El prompt es versionado: `data/prompt_ufem.md` — cualquier cambio requiere
  re-evaluar contra las 73 (`docs/capa2-llm.md`). El prompt incluye la advertencia
  de que los delitos sexuales por sí solos **no** son `femicidio`/`tentativa`.
- Reversión: `extraer --reset-llm` (filas con `tipo_caso_origen = 'llm'`; las `no_aplica`
  vuelven a `relevante` y la próxima etapa `embed` las re-indexa). Las correcciones
  manuales tienen `tipo_caso_origen = 'manual'` (y `llm_model IS NULL`).
- `dataset_tipo_caso.csv` (las 73) es el set dorado v1 **congelado**: no se edita;
  las correcciones nuevas van a otro archivo (`revisar-capa2 exportar`).
- Umbral: `LLM_UMBRAL_CONFIANZA=0.6` (default del código y valor de producción).
  `.env.example` trae `0.0`, que desactiva la abstención: corregirlo al copiarlo.
- Después de cambiar el prompt, el CLI, las migraciones o las dependencias:
  `docker compose build ingest-job femiscraper-mcp` y recrear `femiscraper-mcp`.

### Migraciones de schema

```bash
# Generar migración tras cambiar models.py:
uv run alembic revision --autogenerate -m "descripcion"

# Aplicar:
uv run alembic upgrade head

# Rollback:
uv run alembic downgrade -1
```

### Build Docker (validación pre-archive)

```bash
docker compose build
docker compose run --rm app python -m femiscraper.main --help
```

### Nota: `uv run` vs Docker

- **Desarrollo:** código Python con `uv run` en el host, Postgres en Docker
- **Validación final:** `docker compose` completo antes de archivar un change

## Convenciones de Git

- **Nunca** agregar `Co-Authored-By: Claude` ni ninguna línea de co-autoría en los commits.

## Workflow OpenSpec

Cada feature: `/openspec-propose "<feature>"` → revisar → `/openspec-apply-change` → `/openspec-archive-change`.

## Documentación relacionada

- `README.md` — qué es, instalación, CLI, variables de entorno, tests y cómo reproducir las evaluaciones
- `ARCHITECTURE.md` — arquitectura, modelo de datos, capas de clasificación, MCP, despliegue y operación
- `docs/README.md` — índice de `docs/` (resultados, ADRs 0001–0003, postmortems, protocolos)
- `docs/capa2-llm.md` — evaluación de la capa 2 contra las 73 doradas
- `docs/subclasificador-tipo-caso.md` — por qué el ML estadístico fue descartado

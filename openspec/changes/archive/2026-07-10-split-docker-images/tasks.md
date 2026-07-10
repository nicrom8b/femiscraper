# Tasks — split-docker-images

## 1. Extra `ml` en pyproject

- [x] 1.1 Mover `sentence-transformers` de `dependencies` a `[project.optional-dependencies] ml` en `pyproject.toml`
- [x] 1.2 Regenerar lockfile: `uv lock` — verificar diff coherente en `uv.lock`
- [x] 1.3 `uv sync --extra ml` local (el entorno de dev conserva ML) y correr suite completa: `uv run pytest -m "not slow"` — mismo resultado que el baseline de main al momento de implementar (263 passed al 2026-07-10; re-verificar contra main antes de empezar)
- [x] 1.4 Simular entorno batch: `uv sync` (sin extra) en un venv temporal y verificar `python -c "from femiscraper.main import main"` — importa sin error

## 2. Guard de import con mensaje accionable

- [x] 2.1 Test en `tests/test_cli_embed.py`: mockear el import de `femiscraper.embeddings.local` para que lance `ImportError` → invocar `cmd_embed` → espera exit code != 0 y mensaje "uv sync --extra ml" en stderr
- [x] 2.2 Correr test — debe fallar
- [x] 2.3 Implementar try/except ImportError en `_make_local_embedder()` de `main.py` (ver design.md §3)
- [x] 2.4 Correr test — passed
- [x] 2.5 `uv run ruff check femiscraper/main.py` — sin errores

## 3. Dockerfile multi-stage

- [x] 3.1 Reestructurar `Dockerfile`: stage `base` (uv + apt + WORKDIR), target `batch` (`uv sync --frozen --no-dev`), target `serve` (`uv sync --frozen --no-dev --extra ml`)
- [x] 3.2 `docker build --target batch -t femiscraper:batch .` — compila
- [x] 3.3 `docker build --target serve -t femiscraper:serve .` — compila
- [x] 3.4 Registrar tamaños con `docker images` (para el ADR) — batch 723MB, serve 8.4GB (torch con CUDA; ver ADR)

## 4. docker-compose targets

- [x] 4.1 Servicio `app`: agregar `build: {context: ., target: batch}`
- [x] 4.2 Servicio `femiscraper-mcp`: agregar `build: {context: ., target: serve}`
- [x] 4.3 `docker compose build` — ambos servicios compilan con su target

## 5. Verificación end-to-end

- [x] 5.1 `docker compose run --rm app python -m femiscraper.main scrape --help` — funciona en imagen batch
- [x] 5.2 `docker compose run --rm app python -m femiscraper.main classify --dry-run` — funciona en imagen batch (requiere postgres up). Nota: `app` usa `.env` con `DB_URL=localhost` (pensado para `uv run` en host); para correrlo containerizado hace falta `DB_URL` apuntando a `postgres:5432` — gap preexistente, no introducido por este change
- [x] 5.3 `docker compose run --rm app python -c "import sentence_transformers"` — DEBE fallar (extra no filtrado)
- [x] 5.4 `docker compose run --rm app python -m femiscraper.main embed` — falla con mensaje "uv sync --extra ml" (no ImportError crudo). OJO: sin `--dry-run` — esa rama hace `return` antes de construir el embedder y nunca dispararía el guard (ver `test_embed_dry_run_imprime_conteo_y_no_invoca_embedder`). El guard corre antes de abrir sesión de DB, así que este check no requiere postgres
- [x] 5.5 `docker compose up -d femiscraper-mcp` + `curl -f localhost:8000/health` — imagen serve funciona igual que antes. Además se verificó el flujo MCP completo (streamable HTTP, `list_tools`, `buscar_noticias` con resultados reales)

## 6. Documentación

- [x] 6.1 Crear `docs/adr/0001-monolito-modular.md`: contexto (1 dev, 1 consumidor MCP, corpus 1.5k), decisión (monolith-first, 2 imágenes), alternativa descartada (microservicios — el acoplamiento real es el schema), criterios medibles de extracción futura (>1 equipo, >1 consumidor no-MCP, escalado asimétrico de retrieval), camino de extracción (corte por DB: ingest escribe / RAG lee), tamaños de imagen medidos en 3.4
- [x] 6.2 Actualizar `ARCHITECTURE.md`: sección de deployment con los dos targets y qué subcomando corre en cuál
- [x] 6.3 Actualizar `README.md`: comandos de build/run por imagen

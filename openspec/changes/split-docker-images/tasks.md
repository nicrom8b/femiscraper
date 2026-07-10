# Tasks — split-docker-images

## 1. Extra `ml` en pyproject

- [ ] 1.1 Mover `sentence-transformers` de `dependencies` a `[project.optional-dependencies] ml` en `pyproject.toml`
- [ ] 1.2 Regenerar lockfile: `uv lock` — verificar diff coherente en `uv.lock`
- [ ] 1.3 `uv sync --extra ml` local (el entorno de dev conserva ML) y correr suite completa: `uv run pytest -m "not slow"` — mismo resultado que el baseline de main al momento de implementar (263 passed al 2026-07-10; re-verificar contra main antes de empezar)
- [ ] 1.4 Simular entorno batch: `uv sync` (sin extra) en un venv temporal y verificar `python -c "from femiscraper.main import main"` — importa sin error

## 2. Guard de import con mensaje accionable

- [ ] 2.1 Test en `tests/test_cli_embed.py`: mockear el import de `femiscraper.embeddings.local` para que lance `ImportError` → invocar `cmd_embed` → espera exit code != 0 y mensaje "uv sync --extra ml" en stderr
- [ ] 2.2 Correr test — debe fallar
- [ ] 2.3 Implementar try/except ImportError en `_make_local_embedder()` de `main.py` (ver design.md §3)
- [ ] 2.4 Correr test — passed
- [ ] 2.5 `uv run ruff check femiscraper/main.py` — sin errores

## 3. Dockerfile multi-stage

- [ ] 3.1 Reestructurar `Dockerfile`: stage `base` (uv + apt + WORKDIR), target `batch` (`uv sync --frozen --no-dev`), target `serve` (`uv sync --frozen --no-dev --extra ml`)
- [ ] 3.2 `docker build --target batch -t femiscraper:batch .` — compila
- [ ] 3.3 `docker build --target serve -t femiscraper:serve .` — compila
- [ ] 3.4 Registrar tamaños con `docker images` (para el ADR)

## 4. docker-compose targets

- [ ] 4.1 Servicio `app`: agregar `build: {context: ., target: batch}`
- [ ] 4.2 Servicio `femiscraper-mcp`: agregar `build: {context: ., target: serve}`
- [ ] 4.3 `docker compose build` — ambos servicios compilan con su target

## 5. Verificación end-to-end

- [ ] 5.1 `docker compose run --rm app python -m femiscraper.main scrape --help` — funciona en imagen batch
- [ ] 5.2 `docker compose run --rm app python -m femiscraper.main classify --dry-run` — funciona en imagen batch (requiere postgres up)
- [ ] 5.3 `docker compose run --rm app python -c "import sentence_transformers"` — DEBE fallar (extra no filtrado)
- [ ] 5.4 `docker compose run --rm app python -m femiscraper.main embed` — falla con mensaje "uv sync --extra ml" (no ImportError crudo). OJO: sin `--dry-run` — esa rama hace `return` antes de construir el embedder y nunca dispararía el guard (ver `test_embed_dry_run_imprime_conteo_y_no_invoca_embedder`). El guard corre antes de abrir sesión de DB, así que este check no requiere postgres
- [ ] 5.5 `docker compose up -d femiscraper-mcp` + `curl -f localhost:8000/health` — imagen serve funciona igual que antes

## 6. Documentación

- [ ] 6.1 Crear `docs/adr/0001-monolito-modular.md`: contexto (1 dev, 1 consumidor MCP, corpus 1.5k), decisión (monolith-first, 2 imágenes), alternativa descartada (microservicios — el acoplamiento real es el schema), criterios medibles de extracción futura (>1 equipo, >1 consumidor no-MCP, escalado asimétrico de retrieval), camino de extracción (corte por DB: ingest escribe / RAG lee), tamaños de imagen medidos en 3.4
- [ ] 6.2 Actualizar `ARCHITECTURE.md`: sección de deployment con los dos targets y qué subcomando corre en cuál
- [ ] 6.3 Actualizar `README.md`: comandos de build/run por imagen

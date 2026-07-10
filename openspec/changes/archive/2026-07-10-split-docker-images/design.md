# Design — split-docker-images

## Decisiones

### 1. Extra opcional `ml` en vez de paquete separado o repo separado

Alternativas evaluadas:

| Opción | Veredicto |
|---|---|
| **Extra `ml` en pyproject** (elegida) | Un solo pyproject, un solo lockfile, cero duplicación. `uv sync --extra ml` es el único switch. |
| Paquete `femiscraper-core` compartido + 2 paquetes | Overhead de workspaces/publicación sin beneficio — nadie más consume el core. |
| Repos separados (microservicios) | Descartado en sesión de diseño 2026-07-10: no hay drivers (1 dev, 1 consumidor, corpus 1.5k). El acoplamiento real es el schema de DB y no desaparece con el split. Ver ADR. |

Solo `sentence-transformers` va al extra: es la única dependencia que arrastra peso significativo (torch). `scikit-learn` queda en core porque `classify` es batch. `mcp`/`uvicorn` quedan en core porque son livianos y separar más targets no paga su complejidad.

### 2. Dockerfile multi-stage con targets, no dos Dockerfiles

Un solo `Dockerfile` con `FROM base AS batch` / `FROM base AS serve` mantiene las capas comunes (uv, apt, copy de código) escritas una vez y cacheadas. `docker compose build` elige por `build.target`.

```dockerfile
FROM python:3.13-slim AS base
# ... uv, apt, WORKDIR (igual que hoy)
COPY pyproject.toml uv.lock ./

FROM base AS batch
RUN uv sync --frozen --no-dev
COPY femiscraper ./femiscraper
COPY alembic.ini alembic ./

FROM base AS serve
RUN uv sync --frozen --no-dev --extra ml
COPY femiscraper ./femiscraper
COPY alembic.ini alembic ./
```

### 3. Guard de import: falla en la factory, no en cada call-site

`main.py` ya importa `LocalEmbedder` de forma lazy dentro de `_make_local_embedder()`. El guard se centraliza ahí:

```python
def _make_local_embedder(...) -> Embedder:
    try:
        from femiscraper.embeddings.local import LocalEmbedder
    except ImportError:
        print(
            "ERROR: este comando requiere las dependencias ML. "
            "Instalá con: uv sync --extra ml (o usá la imagen Docker 'serve').",
            file=sys.stderr,
        )
        sys.exit(1)
    ...
```

`mcp-serve` llega al mismo guard vía el lifespan (`build_retriever()` usa la misma factory). No se agregan checks por subcomando.

### 4. Verificación

No hay CI en el repo; la verificación es un task de build explícito:

1. `docker compose build app femiscraper-mcp` — ambos targets compilan.
2. `docker compose run --rm app python -m femiscraper.main scrape --help` — la imagen batch importa `main.py` completo sin ML.
3. `docker compose run --rm app python -c "import sentence_transformers"` — DEBE fallar (confirma que el extra no se filtró).
4. `docker compose up femiscraper-mcp` + `curl /health` — la imagen serve sigue funcionando igual que hoy.
5. Tamaños: `docker images` documentado en el ADR (esperado: batch ~300-400 MB vs serve ~3 GB).

## Riesgos

- **Import module-level accidental futuro**: cualquier PR que agregue `from femiscraper.embeddings.local import ...` a nivel módulo en el camino de scrape/classify rompe batch. El paso de verificación 2-3 queda documentado en el ADR como check pre-release.
- **`uv.lock`**: el extra ya existe en el lock (grupo `eval` sienta precedente); mover la dep requiere `uv lock` regenerado y commiteado.

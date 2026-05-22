## Why

El change `add-pgvector-schema` deja el schema y el repository listos para recibir vectores, pero no hay quien los produzca. Para poder embebir noticias (`add-embedding-pipeline`) y evaluar modelos candidatos (notebook one-off de F4), necesitamos un módulo `femiscraper/embeddings/` con:

- Una interfaz uniforme (`Embedder` ABC) que abstraiga las diferencias entre proveedores (prefijos para e5, `input_type` para Voyage, dim configurable para OpenAI).
- Implementaciones para los 5 modelos del eval del spec maestro `vectorization.md`.
- Un `FakeEmbedder` determinístico para tests rápidos sin descargar modelos ni llamar APIs.

Este change introduce solo los embedders. La pipeline de indexación y la integración con el CLI van en el siguiente change (`add-embedding-pipeline`).

## What Changes

- Nuevo paquete `femiscraper/embeddings/` con:
  - `embedder.py` — `Embedder` ABC + atributos `name`, `name_safe`, `dim`, y métodos `embed_documents(texts) -> list[list[float]]` / `embed_query(query) -> list[float]`.
  - `local.py` — `LocalEmbedder(model_id, dim, passage_prefix="", query_prefix="", device=None)` usando `sentence-transformers`. Cubre los 3 modelos open: mpnet multilingual, hiiamsid es, e5 multilingual.
  - `voyage.py` — `VoyageEmbedder(model="voyage-3", api_key=None)` usando el SDK `voyageai`, con `input_type="document"` vs `"query"` y backoff exponencial `[1s, 4s, 16s]` en `RateLimitError`.
  - `openai.py` — `OpenAIEmbedder(model="text-embedding-3-small", dim=1536, api_key=None)` usando el SDK `openai`. Dim configurable via Matryoshka.
- Nuevas dependencias: `sentence-transformers`, `voyageai`, `openai`.
- Settings nuevos en `femiscraper/config.py`:
  - `VOYAGE_API_KEY: SecretStr | None = None`
  - `OPENAI_API_KEY: SecretStr | None = None`
- Tests en `tests/embeddings/`:
  - `conftest.py` con `FakeEmbedder` determinístico (hash(texto) → vector).
  - `test_embedder_local.py` — dim correcta, prefijo passage/query aplicado.
  - `test_embedder_voyage.py` — `input_type` correcto, retry on rate limit (mock del SDK).
  - `test_embedder_openai.py` — dim Matryoshka, prefijo no aplicado (mock del SDK).
  - `test_fake_embedder.py` — determinismo y dim correcta.

## Capabilities

### New Capabilities

- `embeddings`: contrato del módulo `femiscraper/embeddings/` — `Embedder` ABC y las 4 implementaciones concretas (Local, Voyage, OpenAI, Fake).

### Modified Capabilities

(ninguna — solo se agregan settings nuevos, no se modifican los existentes)

## Impact

- **Código nuevo:**
  - `femiscraper/embeddings/__init__.py`
  - `femiscraper/embeddings/embedder.py`
  - `femiscraper/embeddings/local.py`
  - `femiscraper/embeddings/voyage.py`
  - `femiscraper/embeddings/openai.py`
  - `tests/embeddings/__init__.py`
  - `tests/embeddings/conftest.py` (con `FakeEmbedder`)
  - `tests/embeddings/test_embedder_local.py`
  - `tests/embeddings/test_embedder_voyage.py`
  - `tests/embeddings/test_embedder_openai.py`
  - `tests/embeddings/test_fake_embedder.py`
- **Código modificado:**
  - `femiscraper/config.py` — agrega 2 settings opcionales.
  - `.env.example` — agrega `VOYAGE_API_KEY=` y `OPENAI_API_KEY=`.
  - `pyproject.toml` — `uv add sentence-transformers voyageai openai`.
- **Sin cambios** en schema, CLI, scrapers ni repository.
- **Dependencia previa:** `add-pgvector-schema` debe estar aplicado para que `EMBEDDING_DIM` y `EMBEDDING_MODEL` existan en settings.

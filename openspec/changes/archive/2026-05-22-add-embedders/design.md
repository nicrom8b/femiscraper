## Context

El spec maestro `vectorization.md` define 5 modelos candidatos (3 open vía sentence-transformers, 2 commerciales vía API) y un contrato abstracto `Embedder`. Las diferencias importantes entre proveedores:

- **e5 multilingual** requiere prefijos literales `"passage: "` (documentos) y `"query: "` (queries). Sin esos prefijos, el MRR cae bruscamente.
- **Voyage** distingue contexto via `input_type="document"` vs `"query"` en el SDK; no usa prefijos textuales.
- **OpenAI text-embedding-3-small** soporta `dimensions=N` (Matryoshka) y no distingue document/query.
- **mpnet** y **hiiamsid** no requieren ninguna distinción.

La abstracción `Embedder` debe ocultar todas estas diferencias detrás de dos métodos: `embed_documents(texts)` y `embed_query(query)`. Sin esto, el pipeline y el notebook de eval terminan haciendo `if isinstance(...)` en todos lados.

## Goals / Non-Goals

**Goals:**
- Una sola interfaz para los 4 proveedores (3 open + 2 API), uniforme en input/output.
- `FakeEmbedder` determinístico para tests rápidos (sin red, sin GPU, < 1 ms por texto).
- Retries automáticos para los embedders de API ante rate limit.
- Errores no-recuperables (texto inválido, modelo rechaza) → propaga excepción; quien lo decida manejar es la pipeline, no el embedder.

**Non-Goals:**
- Indexar embeddings en la BD (es trabajo del pipeline).
- Elegir cuál es el "mejor" embedder (lo decide el notebook de eval).
- Persistencia / cache en disco de embeddings (el cache vive en el notebook, no en el módulo).
- Chunking sub-artículo (fuera de scope de F4 según spec maestro).

## Decisions

### `Embedder` como ABC con atributos de clase, no método

**Decisión:** El `Embedder` ABC declara `name`, `name_safe` y `dim` como atributos de clase (no métodos), poblados por cada subclase en `__init__`.

**Alternativa considerada:** Métodos `@property` (`embedder.name`, `embedder.dim`).

**Rationale:** Los tres atributos son inmutables después de la construcción y no requieren cómputo. Atributos planos son más simples para tests (`assert embedder.dim == 768`) y para serialización (`embedder.name` se persiste en `embedding_model` de la BD).

### LocalEmbedder único para los 3 modelos open

**Decisión:** Una sola clase `LocalEmbedder(model_id, dim, passage_prefix="", query_prefix="", device=None)` cubre mpnet, hiiamsid y e5. La distinción entre modelos vive en los argumentos de construcción.

**Alternativa considerada:** Una subclase por modelo (`MpnetEmbedder`, `HiiamsidEmbedder`, `E5Embedder`).

**Rationale:** Los 3 modelos comparten exactamente el mismo flujo: cargar via `SentenceTransformer(model_id)`, opcionalmente prepend de prefijo, `model.encode(texts)`. La única diferencia entre e5 y los otros son los prefijos, que ya son parámetros del constructor. Subclases agregarían overhead sin valor.

### Backoff exponencial para APIs

**Decisión:** `VoyageEmbedder` y `OpenAIEmbedder` reintentan ante `RateLimitError` con `[1s, 4s, 16s]` (máximo 3 reintentos). Después del último, propagan la excepción al caller.

**Alternativa considerada:** `tenacity` decorator declarativo.

**Rationale:** El spec maestro lo define exactamente así (REQ-VEC-05). Implementarlo a mano con `time.sleep` y un loop es 10 líneas, sin dependencia extra. `tenacity` agrega un paquete por una funcionalidad trivial. Para errores no-rate-limit (timeouts, 500s) la excepción se propaga sin retry — el pipeline decide qué hacer.

### `FakeEmbedder` determinístico por hash

**Decisión:** `FakeEmbedder(dim=768)` genera el vector via `hashlib.sha256(text.encode()).digest()` → reinterpretar como `dim` floats. Mismo texto → mismo vector siempre.

**Alternativa considerada:**
- `random.seed(text)` + `[random() for _ in range(dim)]` — funciona pero `random` no es thread-safe.
- Modelo real "tiny" (e.g., `all-MiniLM-L6-v2`) — descarga 90MB en CI, contradice el objetivo del fake.

**Rationale:** SHA256 es determinístico, rápido (< 1µs), zero-dep, y permite tests que validan "el mismo texto produce el mismo vector". Los vectores no tienen significado semántico, pero los tests del pipeline y del repo no necesitan semántica — necesitan determinismo y dim correcta.

### Empty list handling

**Decisión:** `Embedder.embed_documents([])` retorna `[]` sin invocar el modelo subyacente (REQ-VEC-03). Implementado en el ABC como guard antes del `_encode` abstracto, así cada subclase no lo repite.

**Rationale:** Evita llamadas innecesarias al SDK (costo cero para API, sí costo de latencia y conexión). Es un caso típico al recorrer batches que terminan vacíos.

### API keys via Pydantic SecretStr

**Decisión:** `VoyageEmbedder(api_key: SecretStr | None = None)`. Si es `None`, lee de `settings.VOYAGE_API_KEY`. Si ambos son None, levanta `ValueError` en `__init__`.

**Rationale:** Consistente con `config.py` que ya usa `SecretStr` para secretos. Permite override explícito en notebooks/tests sin tocar `.env`.

## Risks / Trade-offs

- **`sentence-transformers` pesa ~500 MB con torch** → ya está implícito en F4 según el spec maestro. Para mantenerlo opcional, dejar las dependencias de API (`voyageai`, `openai`) como `optional-dependencies` en `pyproject.toml` (extras `[eval]`). Las locales sí son obligatorias.
- **Drift del modelo en HuggingFace** → spec maestro lo lista como riesgo bajo. Si pasa, se descarga snapshot local con `model.save_pretrained()` antes del eval. Fuera de scope inmediato.
- **Tests del LocalEmbedder son lentos** (~10s para cargar el modelo) → mitigar marcándolos como `@pytest.mark.slow` y excluyéndolos del run default. La suite rápida usa solo `FakeEmbedder` y mocks.
- **Voyage / OpenAI tests requieren mockear el SDK** → patron típico, sin riesgo. Documentado en cada test.

## 1. Dependencias y settings

- [x] 1.1 `uv add sentence-transformers` (cliente local).
- [x] 1.2 `uv add --optional eval voyageai openai` (clientes API — opcionales, solo necesarios durante el eval o si se elige un modelo comercial en producción).
- [x] 1.3 En `femiscraper/config.py`, agregar:
  - `VOYAGE_API_KEY: SecretStr | None = None`
  - `OPENAI_API_KEY: SecretStr | None = None`
- [x] 1.4 En `.env.example`, agregar:
  ```
  # F4 — opcionales (eval / proveedor comercial)
  VOYAGE_API_KEY=
  OPENAI_API_KEY=
  ```

## 2. Embedder ABC

- [x] 2.1 Crear `femiscraper/embeddings/__init__.py` (vacío).
- [x] 2.2 Crear `femiscraper/embeddings/embedder.py` con:
  - Clase abstracta `Embedder(ABC)` con atributos `name`, `name_safe`, `dim` (declarados en `__init__` de subclases).
  - Método público `embed_documents(texts)` que retorna `[]` si `texts == []`; en otro caso delega a `_encode_documents(texts)` abstracto.
  - Método público `embed_query(query)` que delega a `_encode_query(query)` abstracto.
- [x] 2.3 Helper para `name_safe`: `re.sub(r"[^a-zA-Z0-9_]", "_", name)`.

## 3. LocalEmbedder

- [x] 3.1 Crear `femiscraper/embeddings/local.py` con `LocalEmbedder(Embedder)`:
  - Constructor: `model_id, dim, passage_prefix="", query_prefix="", device=None`. Carga `SentenceTransformer(model_id, device=device or "auto")`.
  - `_encode_documents(texts)`: si `passage_prefix`, prepend a cada texto; llamar `model.encode(textos, convert_to_numpy=True).tolist()`.
  - `_encode_query(query)`: si `query_prefix`, prepend; llamar `model.encode([query], ...)[0].tolist()`.
- [x] 3.2 Tests en `tests/embeddings/test_embedder_local.py` (marcar `@pytest.mark.slow`):
  - `test_local_embedder_sin_prefijos_no_modifica_texto` — usar un model mock o tracer.
  - `test_local_embedder_aplica_prefijo_passage_e5`.
  - `test_local_embedder_aplica_prefijo_query_e5`.
  - `test_local_embedder_dim_correcta_mpnet` — requiere descarga real, marcar lento.

## 4. VoyageEmbedder

- [x] 4.1 Crear `femiscraper/embeddings/voyage.py` con `VoyageEmbedder(Embedder)`:
  - Constructor: `model="voyage-3"`, `api_key: SecretStr | None = None`. Si `api_key is None`, leer `settings.VOYAGE_API_KEY`. Si ambos None → `ValueError`.
  - Atributo `dim`: hard-coded 1024 para `voyage-3` (lookup table en módulo).
  - `_encode_documents(texts)`: `client.embed(texts, model=self._model, input_type="document").embeddings`.
  - `_encode_query(query)`: `client.embed([query], ..., input_type="query").embeddings[0]`.
  - Helper privado `_with_retry(callable)` que reintenta `[1s, 4s, 16s]` en `voyageai.error.RateLimitError`.
- [x] 4.2 Tests en `tests/embeddings/test_embedder_voyage.py` (mockear `voyageai.Client`):
  - `test_voyage_embed_documents_pasa_input_type_document`.
  - `test_voyage_embed_query_pasa_input_type_query`.
  - `test_voyage_retry_on_rate_limit_dos_fallos_luego_exito` (verificar tiempos con `monkeypatch` de `time.sleep`).
  - `test_voyage_rate_limit_persistente_propaga`.
  - `test_voyage_constructor_sin_api_key_falla`.

## 5. OpenAIEmbedder

- [x] 5.1 Crear `femiscraper/embeddings/openai.py` con `OpenAIEmbedder(Embedder)`:
  - Constructor: `model="text-embedding-3-small"`, `dim=1536`, `api_key: SecretStr | None = None`. Lectura de settings idéntica a Voyage.
  - `_encode_documents(texts)`: `client.embeddings.create(input=texts, model=self._model, dimensions=self.dim).data` → extraer `.embedding` de cada item.
  - `_encode_query(query)`: idéntico, pero `input=[query]`.
  - Helper `_with_retry` análogo (en `openai.RateLimitError`).
- [x] 5.2 Tests en `tests/embeddings/test_embedder_openai.py` (mockear `openai.OpenAI`):
  - `test_openai_pasa_dimensions_al_cliente`.
  - `test_openai_dim_matryoshka_truncado` (con dim=512).
  - `test_openai_embed_documents_y_embed_query_mismo_flujo`.
  - `test_openai_retry_on_rate_limit`.
  - `test_openai_constructor_sin_api_key_falla`.

## 6. FakeEmbedder

- [x] 6.1 En `tests/embeddings/conftest.py`, agregar `FakeEmbedder(Embedder)`:
  - Constructor: `dim=768`. `name="fake"`, `name_safe="fake"`.
  - `_encode_documents(texts)`: para cada texto, derivar vector via SHA-256 → reinterpretar bytes como `dim` floats en `[-1, 1]`.
  - `_encode_query(query)`: idem para un solo texto.
- [x] 6.2 Tests en `tests/embeddings/test_fake_embedder.py`:
  - `test_fake_embedder_determinismo` — mismo texto → mismo vector.
  - `test_fake_embedder_dim_respetada`.
  - `test_fake_embedder_textos_distintos_vectores_distintos`.
  - `test_fake_embedder_empty_list` (heredado del ABC).

## 7. Tests del ABC

- [x] 7.1 En `tests/embeddings/test_embedder_abc.py` (usando `FakeEmbedder` como impl concreta):
  - `test_embed_documents_empty_returns_empty`.
  - `test_embed_documents_no_invoca_modelo_en_empty` (spy sobre `_encode_documents`).
  - `test_embed_query_retorna_lista_de_floats_no_anidada`.

## 8. Verificación

- [x] 8.1 `uv run pytest tests/embeddings/ -v -m "not slow"` — tests rápidos pasan.
- [x] 8.2 `uv run pytest tests/embeddings/ -v -m "slow"` — al menos uno corre y carga un modelo real (`mpnet`) para validación end-to-end.
- [x] 8.3 `uv run ruff check femiscraper/embeddings/ tests/embeddings/` — sin errores.
- [x] 8.4 `uv run python -c "from femiscraper.embeddings.local import LocalEmbedder; print(LocalEmbedder)"` — import OK.
- [x] 8.5 `uv run openspec validate add-embedders --strict` — sigue válido.

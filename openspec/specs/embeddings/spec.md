# Embeddings Spec

## Purpose

Define el contrato y las implementaciones del subsistema de embeddings del proyecto femiscraper. Provee una interfaz uniforme (`Embedder`) para generar vectores semánticos a partir de textos, con implementaciones locales (sentence-transformers), remotas (VoyageAI, OpenAI) y una implementación falsa determinística para tests. Los embeddings generados se almacenan en la BD junto con el identificador del modelo utilizado.

## Requirements

### Requirement: Embedder ABC define el contrato uniforme
El sistema SHALL implementar la clase abstracta `Embedder` en `femiscraper/embeddings/embedder.py` con:
- Atributos de instancia: `name: str` (identificador completo del modelo, persistido en `embedding_model` de la BD), `name_safe: str` (slug para nombres de archivo en cache), `dim: int` (dimensión del vector).
- Método abstracto `embed_documents(texts: list[str]) -> list[list[float]]`.
- Método abstracto `embed_query(query: str) -> list[float]`.

`Embedder.embed_documents()` SHALL retornar una lista vacía cuando recibe una lista vacía, sin invocar el modelo subyacente.

#### Scenario: Lista vacía no invoca el modelo
- **WHEN** se llama `embedder.embed_documents([])`
- **THEN** retorna `[]`
- **AND** ningún método subyacente (`SentenceTransformer.encode`, cliente HTTP, etc.) se invoca

#### Scenario: Dim del vector consistente con atributo
- **WHEN** se llama `embedder.embed_documents(["texto"])` para cualquier subclase concreta
- **THEN** el vector retornado tiene exactamente `embedder.dim` componentes

#### Scenario: embed_query retorna un vector único
- **WHEN** se llama `embedder.embed_query("query")` para cualquier subclase concreta
- **THEN** retorna `list[float]` (no `list[list[float]]`) de longitud `embedder.dim`

### Requirement: LocalEmbedder soporta sentence-transformers con prefijos opcionales
El sistema SHALL implementar `LocalEmbedder(model_id: str, dim: int, passage_prefix: str = "", query_prefix: str = "", device: str | None = None)` en `femiscraper/embeddings/local.py` usando la librería `sentence-transformers`. Cuando `passage_prefix` no es vacío, SHALL anteponerlo a cada texto antes de embebir documentos. Cuando `query_prefix` no es vacío, SHALL anteponerlo antes de embebir queries.

#### Scenario: Modelo sin prefijos
- **WHEN** se construye `LocalEmbedder("sentence-transformers/paraphrase-multilingual-mpnet-base-v2", dim=768)` y se llama `embed_documents(["hola"])`
- **THEN** el texto que llega al modelo es exactamente `"hola"` (sin prefijo)

#### Scenario: Modelo e5 aplica prefijo passage
- **WHEN** se construye `LocalEmbedder("intfloat/multilingual-e5-base", dim=768, passage_prefix="passage: ", query_prefix="query: ")` y se llama `embed_documents(["hola"])`
- **THEN** el texto que llega al modelo es exactamente `"passage: hola"`

#### Scenario: Modelo e5 aplica prefijo query
- **WHEN** el mismo `LocalEmbedder` y se llama `embed_query("hola")`
- **THEN** el texto que llega al modelo es exactamente `"query: hola"`

#### Scenario: Atributo name refleja el model_id
- **WHEN** se construye `LocalEmbedder("intfloat/multilingual-e5-base", dim=768)`
- **THEN** `embedder.name == "intfloat/multilingual-e5-base"`
- **AND** `embedder.name_safe` es un slug seguro para nombres de archivo (sin `/`)

### Requirement: VoyageEmbedder usa input_type document/query y reintenta con backoff
El sistema SHALL implementar `VoyageEmbedder(model: str = "voyage-3", api_key: SecretStr | None = None)` en `femiscraper/embeddings/voyage.py` usando el SDK `voyageai`. Internamente:
- `embed_documents(texts)` SHALL invocar al cliente con `input_type="document"`.
- `embed_query(query)` SHALL invocar al cliente con `input_type="query"`.
- Ante `RateLimitError`, SHALL reintentar hasta 3 veces con backoff `[1s, 4s, 16s]`. Después del último reintento fallido, SHALL propagar la excepción.

Si `api_key` es `None` y `settings.VOYAGE_API_KEY` también es `None`, el constructor SHALL levantar `ValueError`.

#### Scenario: embed_documents llama con input_type="document"
- **WHEN** se llama `voyage.embed_documents(["a", "b"])` (con SDK mockeado)
- **THEN** el cliente subyacente recibe `input_type="document"`

#### Scenario: embed_query llama con input_type="query"
- **WHEN** se llama `voyage.embed_query("q")` (con SDK mockeado)
- **THEN** el cliente subyacente recibe `input_type="query"`

#### Scenario: RateLimitError dispara reintentos con backoff
- **WHEN** el cliente lanza `RateLimitError` en las 2 primeras llamadas y un resultado válido en la tercera
- **THEN** `embed_documents` retorna el resultado de la tercera llamada
- **AND** el tiempo total esperado entre intentos respeta el backoff `[1s, 4s]`

#### Scenario: RateLimitError persistente propaga la excepción
- **WHEN** el cliente lanza `RateLimitError` en las 4 llamadas (intento inicial + 3 reintentos)
- **THEN** `embed_documents` propaga `RateLimitError` al caller

#### Scenario: Constructor sin API key falla rápido
- **WHEN** se construye `VoyageEmbedder()` con `settings.VOYAGE_API_KEY=None` y sin pasar `api_key`
- **THEN** el constructor levanta `ValueError` con mensaje describiendo cómo configurar la key

### Requirement: OpenAIEmbedder soporta dim Matryoshka
El sistema SHALL implementar `OpenAIEmbedder(model: str = "text-embedding-3-small", dim: int = 1536, api_key: SecretStr | None = None)` en `femiscraper/embeddings/openai.py` usando el SDK `openai`. El parámetro `dim` SHALL pasarse al cliente como `dimensions=dim`, permitiendo truncar el vector via Matryoshka.

OpenAI no distingue document/query; `embed_documents` y `embed_query` SHALL invocar al cliente de la misma forma (sin `input_type`).

Ante `RateLimitError`, SHALL reintentar hasta 3 veces con backoff `[1s, 4s, 16s]` (idéntico a `VoyageEmbedder`).

Si `api_key` es `None` y `settings.OPENAI_API_KEY` también es `None`, el constructor SHALL levantar `ValueError`.

#### Scenario: Dim Matryoshka se pasa al cliente
- **WHEN** se construye `OpenAIEmbedder(dim=512)` y se llama `embed_documents(["x"])` (con SDK mockeado)
- **THEN** el cliente subyacente recibe `dimensions=512`
- **AND** el vector retornado tiene longitud 512

#### Scenario: Mismo flujo para document y query
- **WHEN** se llaman `embed_documents(["x"])` y `embed_query("x")` con el mismo embedder
- **THEN** ambas invocaciones usan los mismos parámetros del SDK excepto por la forma del texto (lista vs string)

### Requirement: FakeEmbedder produce vectores determinísticos
El sistema SHALL proveer `FakeEmbedder(dim: int = 768)` en `tests/embeddings/conftest.py`. Para un mismo texto, `FakeEmbedder.embed_documents([texto])` SHALL retornar siempre el mismo vector (determinismo basado en hash del texto).

`FakeEmbedder` SHALL ser usable sin conexión a internet, sin descargar modelos, y sin requerir API keys.

#### Scenario: Determinismo
- **WHEN** se llama `fake.embed_documents(["hola", "mundo"])` dos veces
- **THEN** ambas llamadas retornan vectores idénticos

#### Scenario: Dim respetada
- **WHEN** se construye `FakeEmbedder(dim=384)` y se llama `embed_query("x")`
- **THEN** el vector retornado tiene exactamente 384 componentes

#### Scenario: Textos distintos producen vectores distintos
- **WHEN** se llama `fake.embed_documents(["a", "b"])`
- **THEN** los dos vectores resultantes son distintos

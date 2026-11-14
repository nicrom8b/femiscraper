from datetime import date

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    FECHA_LIMITE: date = date(2025, 1, 1)
    DB_URL: str
    LOG_LEVEL: str = "INFO"
    DELAY_ARTICULO: float = 2.0
    DELAY_PAGINA: float = 3.0
    EMBEDDING_MODEL: str = "intfloat/multilingual-e5-base"
    EMBEDDING_DIM: int = 768
    # Búsqueda sobre `noticia_fragmentos` (nota completa en fragmentos con el
    # título). En False se usa el vector único de `noticias.embedding`.
    FRAGMENTOS_ACTIVOS: bool = False
    # Tope de hilos de CPU del modelo local (ver LocalEmbedder).
    EMBEDDING_THREADS: int = 2
    # Directorio local con los pesos del modelo (p.ej. bajado con
    # scripts/setup_e5_model.sh). El nombre registrado sigue siendo EMBEDDING_MODEL.
    EMBEDDING_MODEL_PATH: str | None = None
    MCP_HOST: str = "0.0.0.0"
    MCP_PORT: int = 8001
    MCP_PATH: str = "/mcp"
    VOYAGE_API_KEY: SecretStr | None = None
    OPENAI_API_KEY: SecretStr | None = None

    # Capa 2 vía LLM — DeepSeek V4 Flash por OpenCode Go (ADR-001, sv-chatbot)
    LLM_MODEL: str = "openai/deepseek-v4-flash"
    LLM_BASE_URL: str = "https://opencode.ai/zen/go/v1"
    OPENCODE_GO_API_KEY: SecretStr | None = None
    # Piso de confianza para asignar `tipo_caso`. Por debajo, el resultado
    # queda como duda (`tipo_caso=NULL`, `requiere_revision=True`) para
    # revisión manual. En 0.0 la abstención era inalcanzable.
    LLM_UMBRAL_CONFIANZA: float = 0.6
    # Corte por llamada. Sin timeout, un cuelgue del proveedor deja el lote
    # (y el `ingest` desatendido) esperando indefinidamente.
    LLM_TIMEOUT: float = 120.0
    LLM_NUM_RETRIES: int = 2
    # Tope de tokens por llamada. DeepSeek V4 razona antes de responder y esos
    # tokens también consumen el presupuesto: con 4096 el JSON de la capa 2
    # quedaba truncado o vacío en noticias largas o ambiguas.
    LLM_MAX_TOKENS: int = 8192

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()

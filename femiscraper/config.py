from datetime import date

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    FECHA_LIMITE: date = date(2025, 1, 1)
    DB_URL: str
    LOG_LEVEL: str = "INFO"
    # Mínimo de días sin notas nuevas antes de avisar por un medio en la ingesta;
    # el umbral real de cada medio es max(este, 2 × p90 de sus huecos).
    ALERTA_FUENTE_DIAS: int = 4
    DELAY_ARTICULO: float = 2.0
    DELAY_PAGINA: float = 3.0
    EMBEDDING_MODEL: str = "intfloat/multilingual-e5-base"
    EMBEDDING_DIM: int = 768
    # Tope de hilos de CPU del modelo local (ver LocalEmbedder).
    EMBEDDING_THREADS: int = 2
    # Directorio local con los pesos del modelo (p.ej. bajado con
    # scripts/setup_e5_model.sh). El nombre registrado sigue siendo EMBEDDING_MODEL.
    EMBEDDING_MODEL_PATH: str | None = None
    MCP_HOST: str = "0.0.0.0"
    MCP_PORT: int = 8001
    MCP_PATH: str = "/mcp"
    # Acceso público (mcp.siempre-vivas.com, change `mcp-publico`). Caddy marca
    # el tráfico público; el chatbot entra por la red interna sin límite.
    MCP_HOSTS_PERMITIDOS: list[str] = [
        "mcp.siempre-vivas.com",
        "femiscraper-mcp:8001",
        "localhost:8001",
        "127.0.0.1:8001",
    ]
    # Una respuesta del chatbot usa 4 llamadas (mediana), 11 (p90) y hasta 28:
    # el límite por minuto deja pasar dos preguntas largas seguidas. Lo costoso (e5)
    # lo acota MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS.
    MCP_LIMITE_POR_MINUTO: int = 60
    MCP_LIMITE_POR_HORA: int = 300
    # buscar_noticias calcula embeddings en CPU: tope de búsquedas públicas a la vez.
    MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS: int = 2
    MCP_RETENCION_DIAS: int = 180
    # Secreto para seudonimizar la IP (HMAC con sal diaria). Sin él, el servidor
    # rechaza las llamadas públicas en vez de guardar un hash débil.
    MCP_SAL_IP: SecretStr | None = None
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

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
    MCP_HOST: str = "0.0.0.0"
    MCP_PORT: int = 8001
    MCP_PATH: str = "/mcp"
    VOYAGE_API_KEY: SecretStr | None = None
    OPENAI_API_KEY: SecretStr | None = None

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()

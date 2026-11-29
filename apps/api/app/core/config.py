from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://peoplegraph:peoplegraph_dev_only@localhost:5432/peoplegraph"
    cors_origins: str = "http://localhost:3000"

    # Phase 0 chat runtime switch: "ollama" or "gemini"
    chat_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    gemini_model: str = "gemini-3.8-flash"
    gemini_api_key: str = ""
    chat_timeout_seconds: float = 30.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

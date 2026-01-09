"""
Application configuration using Pydantic settings.
"""
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    
    All settings can be overridden via environment variables or .env file.
    """
    
    # Environment
    ENV: Literal["dev", "prod"] = "dev"
    LOG_LEVEL: str = "INFO"
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/resume_builder"
    
    # Azure OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_API_BASE: str = ""
    OPENAI_API_VERSION: str = "2024-02-15-preview"
    
    # Model Configuration
    GPT4O_DEPLOYMENT: str = "gpt-4o"
    GPT4O_MINI_DEPLOYMENT: str = "gpt-4o-mini"
    EMBEDDING_DEPLOYMENT: str = "text-embedding-3-large"
    
    # Generation Settings
    DEFAULT_MODEL: str = "gpt-4o-mini"
    MAX_TOKENS: int = 2000
    TEMPERATURE: float = 0.3
    
    # Model Provider Configuration
    MODEL_PROVIDER: str = "openai"  # openai, azure_openai, anthropic, google
    AZURE_OPENAI_ENDPOINT: str | None = None
    AZURE_OPENAI_API_KEY: str | None = None
    AZURE_OPENAI_DEPLOYMENT: str = "gpt-4o"
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT: str = "text-embedding-3-large"
    AZURE_OPENAI_API_VERSION: str = "2024-02-15-preview"
    
    # Storage
    BLOB_STORAGE_PATH: str = "./storage/blobs"
    PROMPT_STORAGE_PATH: str = "./prompts"
    VECTOR_STORE_TYPE: str = "faiss"
    FAISS_PATH: str = "./storage/vectorstore/faiss.index"
    AZURE_SEARCH_ENDPOINT: str | None = None
    AZURE_SEARCH_API_KEY: str | None = None
    AZURE_SEARCH_INDEX: str = "resume-chunks"
    VECTOR_STORE_TYPE: str = "memory"
    FAISS_PATH: str = "./storage/vectorstore/faiss.index"
    AZURE_SEARCH_ENDPOINT: str | None = None
    AZURE_SEARCH_API_KEY: str | None = None
    AZURE_SEARCH_INDEX: str = "resume-chunks"
    
    # API Settings
    API_TITLE: str = "Resume Builder API"
    API_VERSION: str = "1.0.0"
    CORS_ORIGINS: str = "*"
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Returns:
        Settings: Application settings
    """
    return Settings()


# Global settings instance
settings = get_settings()

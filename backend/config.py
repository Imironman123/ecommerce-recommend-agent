"""配置管理 - 从环境变量/.env加载所有配置"""
from pydantic_settings import BaseSettings
from typing import List
from functools import lru_cache


class Settings(BaseSettings):
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-secret-key"
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173",
                               "http://localhost:3000", "http://127.0.0.1:3000",
                               "http://localhost:8080", "http://127.0.0.1:8080"]
    DATABASE_URL: str = "postgresql+asyncpg://ecomuser:ecompass@localhost:5432/ecom_agent"
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM（OpenAI 兼容接口，可指向 DeepSeek / ModelScope / 其他网关）
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    OPENAI_MODEL: str = "gpt-4-turbo-preview"
    OPENAI_MODEL_FAST: str = "gpt-3.5-turbo"

    # 嵌入模型（DeepSeek 不提供 embedding；留空则 RAG 入库/检索自动跳过）
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_API_KEY: str = ""
    EMBEDDING_BASE_URL: str = ""

    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8000
    CHROMA_COLLECTION: str = "product_knowledge"
    AGENT_TEMPERATURE: float = 0.7
    AGENT_MAX_TOKENS: int = 2000
    RAG_TOP_K: int = 10
    RAG_SCORE_THRESHOLD: float = 0.6
    RAG_ENABLED: bool = True
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings(): return Settings()


settings = get_settings()

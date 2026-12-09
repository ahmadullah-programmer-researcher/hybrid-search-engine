from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://search_admin:change_me_in_production_2026@postgres:5432/smart_search"
    elasticsearch_url: str = "http://elasticsearch:9200"
    elasticsearch_index: str = "documents_v1"

    embedding_dim: int = 384
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    use_local_fallback_embedder: bool = True

    vectorcore_lib_path: str = "/app/lib/libvectorcore.so"
    api_key: str = "dev-search-api-key-change-me"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173"

    crawl_user_agent: str = "SmartSearchBot/1.0 (+https://example.org/bot)"
    crawl_rate_limit_seconds: float = 1.0
    max_crawl_pages_per_job: int = 25

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

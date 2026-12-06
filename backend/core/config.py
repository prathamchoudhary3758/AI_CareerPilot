import os
from functools import lru_cache
from typing import List
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="allow")
    
    app_name: str = "AI Career Co-Pilot API"
    app_version: str = "0.1.0"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    
    # Free-Tier LLM & Local Embedding Providers (automatic fallback to local rules when keys are empty)
    llm_provider: str = "auto"  # "auto" | "groq" | "gemini" | "grok"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    grok_api_key: str = ""
    grok_model: str = "grok-3-mini"
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    resume_similarity_threshold: float = 0.28
    resume_margin_threshold: float = 0.03

    # Live Job Board API keys (optional Tier 1 JSearch/Adzuna; Tier 2 falls back to public live feeds Jobicy/RemoteOK/Himalayas/Remotive/Arbeitnow)
    rapidapi_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    enable_live_jobs: bool = True
    default_job_country: str = "in"
    
    # Storage / DB Paths
    chroma_db_dir: str = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "chroma")
    database_url: str = ""

    # JWT Authentication
    jwt_secret_key: str = "career-copilot-dev-jwt-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 days

    @property
    def async_database_url(self) -> str:
        """Normalize postgres:// or postgresql:// URLs to postgresql+asyncpg:// and adapt Neon SSL params."""
        url = (self.database_url or "").strip()
        if not url:
            return ""
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]

        parsed = urlparse(url)
        if parsed.query:
            params = dict(parse_qsl(parsed.query, keep_blank_values=True))
            sslmode = params.pop("sslmode", None)
            params.pop("channel_binding", None)
            if sslmode and "ssl" not in params:
                params["ssl"] = sslmode
            new_query = urlencode(params)
            url = urlunparse(parsed._replace(query=new_query))
        return url

@lru_cache()
def get_settings() -> Settings:
    return Settings()

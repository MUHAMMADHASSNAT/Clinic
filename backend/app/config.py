"""Application settings, loaded from environment variables / backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    mongodb_uri: str = "mongodb://localhost:27017/hst_clinic"
    mongodb_db: str = ""  # optional override; otherwise taken from the URI path

    jwt_secret: str = "change-me-in-production-please-32+chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 12

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    anthropic_api_key: str = ""
    openai_api_key: str = ""
    # Model used by CrewAI (LiteLLM model string). Empty = pick a default for whichever key is set.
    llm_model: str = ""
    # Force mock mode even when a key exists ("true"/"false").
    ai_mock_mode: bool = False

    # If set, registering as a doctor requires this code (leave empty for the open demo).
    doctor_invite_code: str = ""

    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_mb: int = 10
    # "disk" keeps files only in UPLOAD_DIR. "mongo" also stores the bytes in MongoDB
    # (needed on serverless hosts like Vercel, where the disk is temporary).
    file_storage: str = "disk"

    # ---- multi-agent specialists (feature flag; false = original single-report flow) ----
    multi_agent_enabled: bool = False
    specialties_file: Path = BASE_DIR / "specialties.yaml"
    formulary_file: Path = BASE_DIR / "formulary.yaml"
    question_bank_file: Path = BASE_DIR / "question_bank.yaml"
    knowledge_dir: Path = BASE_DIR / "knowledge"
    # RAG: "auto" tries Atlas Vector Search, then in-app cosine over stored embeddings, then keyword search.
    vector_backend: str = "auto"
    atlas_vector_index: str = "knowledge_vector_index"
    rag_top_k: int = 5
    # Embeddings: OpenAI or Voyage key (optional). Without one, local sentence-transformers if installed, else keyword search.
    voyage_api_key: str = ""
    embedding_model: str = ""

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def db_name(self) -> str:
        if self.mongodb_db:
            return self.mongodb_db
        tail = self.mongodb_uri.rsplit("/", 1)[-1].split("?", 1)[0]
        return tail or "hst_clinic"

    @property
    def ai_provider(self) -> str:
        """'anthropic' | 'openai' | 'mock'"""
        if self.ai_mock_mode:
            return "mock"
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        return "mock"

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        if self.ai_provider == "anthropic":
            return "anthropic/claude-opus-5-5"
        if self.ai_provider == "openai":
            return "openai/gpt-4o"
        return "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()

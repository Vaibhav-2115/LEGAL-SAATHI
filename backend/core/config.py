"""
Legal Saathi - Core Configuration
Loads environment variables, service settings, and LLM configuration.
"""

import os
from typing import List, Optional
from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ENV_FILE = os.path.join(_ROOT_DIR, ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_ENV_FILE if os.path.exists(_ENV_FILE) else ".env"),
        extra="ignore"
    )

    PROJECT_NAME: str = "Legal Saathi API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"

    # Server settings
    HOST: str = "0.0.0.0"
    PORT: int = Field(default=8000, validation_alias=AliasChoices("BACKEND_PORT", "PORT"))
    
    # CORS - Explicit trusted origins only (no wildcard with credentials)
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ]

    # Cryptographic & Security Keys
    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production"
    MAX_AUDIO_UPLOAD_BYTES: int = 25 * 1024 * 1024  # 25MB

    # AI / LLM Configuration
    GEMINI_API_KEY: str = ""
    PRIMARY_LLM_MODEL: str = "gemini-3.8-flash"
    FALLBACK_LLM_MODEL: str = "local-grounded-synthesis"
    LLM_TIMEOUT_SECONDS: float = 8.0

    # Whisper AI Configuration (STT)
    OPENAI_API_KEY: str = ""
    WHISPER_MODEL: str = "whisper-1"

    # Retrieval Configuration
    TOP_K_CHUNKS: int = 5
    HYBRID_RRF_K: int = 60
    BM25_WEIGHT: float = 0.5
    VECTOR_WEIGHT: float = 0.5

    # Security & Rate Limiting
    MAX_TEXT_LENGTH: int = 5000
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 60

    # Persistence & Supabase Configuration
    DATABASE_PATH: str = "legal_saathi.db"
    DATABASE_URL: Optional[str] = None
    SUPABASE_URL: Optional[str] = None
    SUPABASE_ANON_KEY: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None

    # Payment Gateway Configuration (Razorpay / Cashfree)
    RAZORPAY_KEY_ID: str = "rzp_test_mock_legal_saathi"
    RAZORPAY_KEY_SECRET: str = "rzp_test_secret_legal_saathi"
    RAZORPAY_WEBHOOK_SECRET: str = "rzp_test_webhook_secret"
    ENABLE_MOCK_PAYMENTS: bool = True

    @model_validator(mode="after")
    def _enforce_production_secrets(self):
        if self.ENVIRONMENT == "production" and (
            not self.SECRET_KEY or self.SECRET_KEY == "dev-insecure-secret-key-change-in-production"
        ):
            raise ValueError("SECRET_KEY must be set to a secure random value when ENVIRONMENT=production.")
        return self


settings = Settings()

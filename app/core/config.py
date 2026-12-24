# pyrefly: ignore [missing-import]
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    REFRESH_TOKEN_GRACE_PERIOD_SECONDS: int = 15
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    CORS_ALLOWED_ORIGINS: str = (
        "http://localhost:3000,http://localhost:5173,http://localhost:5174,"
        "http://127.0.0.1:5173,http://127.0.0.1:5174"
    )
    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_FLOW_TOKEN_TTL_MINUTES: int = Field(default=10, ge=5, le=30)
    EMAIL_VERIFICATION_TOKEN_TTL_MINUTES: int = Field(default=30, ge=5, le=1440)
    PASSWORD_RESET_TOKEN_TTL_MINUTES: int = Field(default=30, ge=5, le=1440)
    EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS: int = Field(default=60, ge=1, le=3600)
    MAIL_HOST: str | None = None
    MAIL_PORT: int = Field(default=587, ge=1, le=65535)
    MAIL_USERNAME: str | None = None
    MAIL_PASSWORD: str | None = None
    MAIL_FROM: str | None = None
    MAIL_FROM_NAME: str = "GJob"
    MAIL_STARTTLS: bool = True
    MAIL_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0, le=60)
    SEPAY_WEBHOOK_SECRET: str | None = None
    SEPAY_BANK_NAME: str | None = None
    SEPAY_BANK_BIN: str | None = None
    SEPAY_BANK_ACCOUNT: str | None = None
    SEPAY_ACCOUNT_NAME: str | None = None
    SEPAY_PAYMENT_CODE_PREFIX: str = "GJOB"
    PAYMENT_ORDER_TTL_MINUTES: int = Field(default=30, ge=5, le=120)
    CV_UPLOAD_STORAGE_ROOT: str = "uploads"
    CV_UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024
    CV_EXTRACTED_TEXT_MAX_CHARACTERS: int = Field(default=200_000, ge=1_000, le=2_000_000)
    CV_PHOTO_MAX_BYTES: int = 5 * 1024 * 1024
    CV_PHOTO_MAX_DIMENSION: int = 4096
    # Trong Settings (dù kế thừa BaseSettings hay class thường):
    ai_provider: str = "gemini"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-3.1-flash-lite,gemini-flash-lite-latest"
    ai_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    ai_max_retries: int = Field(default=2, ge=0, le=5)
    ai_recommendation_timeout_seconds: float = Field(default=25.0, ge=20.0, le=30.0)
    ai_recommendation_ollama_num_predict: int = Field(default=512, ge=128, le=1024)
    ollama_llm_model: str = "qwen3:8b"
    ollama_llm_timeout_seconds: float = Field(default=165.0, gt=0, le=180)
    ollama_llm_num_ctx: int = Field(default=10240, ge=1024, le=131_072)
    ollama_llm_num_predict: int = Field(default=4608, ge=1, le=8192)
    ollama_llm_safety_margin: int = Field(default=256, ge=1, le=2048)
    cv_extraction_total_timeout_seconds: float = Field(default=230.0, gt=0, le=230)
    cv_extraction_correction_min_seconds: float = Field(default=60.0, gt=0, le=150)
    cv_extraction_network_margin_seconds: float = Field(default=20.0, ge=10, le=60)
    cv_repair_num_predict: int = Field(default=1024, ge=1, le=1024)
    cv_repair_provider_timeout_seconds: float = Field(default=40.0, gt=0, le=40)
    cv_repair_execution_timeout_seconds: float = Field(default=50.0, gt=0, le=50)
    embedding_provider: str = "ollama"
    embedding_model: str = "bge-m3"
    embedding_num_ctx: int = Field(default=8192,ge=1024,le=8192)
    embedding_num_batch: int = Field(default=4096,ge=1024,le=4096)
    ollama_base_url: str = "http://localhost:11434"
    embedding_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    ranking_cache_root: str = ".cache/recruiter-ranking"
    ranking_model_digest: str = "7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab"

    @field_validator(
        "embedding_provider",
        "embedding_model",
        "ollama_base_url",
        "ollama_llm_model",
        mode="before",
    )
    @classmethod
    def validate_non_blank_embedding_setting(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Embedding settings cannot be blank.")
        return value.strip()

    @field_validator("SEPAY_PAYMENT_CODE_PREFIX", mode="before")
    @classmethod
    def validate_payment_code_prefix(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("SEPAY_PAYMENT_CODE_PREFIX must be a string.")
        normalized = value.strip().upper()
        if not normalized or not normalized.isalnum() or len(normalized) > 12:
            raise ValueError("SEPAY_PAYMENT_CODE_PREFIX must be 1-12 uppercase letters or digits.")
        return normalized

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    @property
    def gemini_fallback_model_list(self) -> list[str]:
        primary = (self.gemini_model or "").strip()
        seen: set[str] = {primary} if primary else set()
        fallbacks: list[str] = []
        for raw in (self.gemini_fallback_models or "").split(","):
            candidate = raw.strip()
            if candidate and candidate not in seen:
                seen.add(candidate)
                fallbacks.append(candidate)
        return fallbacks

    @property
    def cors_origins(self) -> list[str]:
        seen: set[str] = set()
        origins: list[str] = []
        candidates = [
            *(item.strip().rstrip("/") for item in self.CORS_ALLOWED_ORIGINS.split(",")),
            self.FRONTEND_BASE_URL.strip().rstrip("/"),
        ]
        for origin in candidates:
            if origin and origin not in seen:
                seen.add(origin)
                origins.append(origin)
        return origins


settings = Settings()

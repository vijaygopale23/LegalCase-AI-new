import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator

ROOT = Path(__file__).resolve().parents[2]
COOKIE_NAME = "legalcase_session"


class Settings(BaseModel):
    environment: Literal["development", "production", "test"] = "development"
    jwt_secret: SecretStr
    session_minutes: int = Field(default=120, ge=5, le=480)
    cookie_secure: bool = False
    database_path: Path = ROOT / "data/legalcase.sqlite3"
    private_storage_path: Path = ROOT / "data/private"

    max_upload_bytes: int = Field(default=12 * 1024 * 1024, ge=1024, le=30 * 1024 * 1024)
    tesseract_path: str = ""
    legal_corpus_path: Path = ROOT / "data/legal-corpus"
    embedding_model_path: Path = ROOT / "data/embedding-model"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: int = Field(default=25, ge=5, le=90)

    draft_font_path: str = ""
    academic_discovery: bool = False
    question_weights: tuple[float, float, float, float] = (0.35, 0.30, 0.15, 0.20)

    @field_validator("question_weights", mode="before")
    @classmethod
    def validate_question_weights(cls, raw):
        weights = tuple(map(float, raw.split(","))) if isinstance(raw, str) else raw
        if len(weights) != 4 or not all(0 <= item <= 1 for item in weights) or abs(sum(weights) - 1) > 0.00001:
            raise ValueError("QUESTION_WEIGHTS requires four weights between 0 and 1 that total 1")
        return weights

    @field_validator("jwt_secret")
    @classmethod
    def validate_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if len(secret.encode()) < 32 or secret.startswith("replace-with-"):
            raise ValueError("Set JWT_SECRET to a randomly generated secret of at least 32 bytes")
        return value

    @model_validator(mode="after")
    def validate_paths_and_transport(self) -> "Settings":
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("Production requires COOKIE_SECURE=true and an HTTPS origin")
        self.database_path = (ROOT / self.database_path).resolve()
        self.private_storage_path = (ROOT / self.private_storage_path).resolve()
        self.legal_corpus_path = (ROOT / self.legal_corpus_path).resolve()
        self.embedding_model_path = (ROOT / self.embedding_model_path).resolve()
        public_root = (ROOT / "frontend").resolve()
        if any(path.is_relative_to(public_root) for path in (self.database_path, self.private_storage_path)):
            raise ValueError("The database and private storage must be outside the frontend directory")
        if any(path.is_relative_to(self.private_storage_path) or self.private_storage_path.is_relative_to(path)
               for path in (self.legal_corpus_path, self.embedding_model_path)):
            raise ValueError("The public corpus, embedding artifacts and private storage must use separate directories")
        return self


def load_settings() -> Settings:
    values = {**dotenv_values(ROOT / ".env"), **os.environ}
    environment_keys = {
        "APP_ENV": "environment",
        "JWT_SECRET": "jwt_secret",
        "SESSION_MINUTES": "session_minutes",
        "COOKIE_SECURE": "cookie_secure",
        "DATABASE_PATH": "database_path",
        "PRIVATE_STORAGE_PATH": "private_storage_path",
        "MAX_UPLOAD_BYTES": "max_upload_bytes",
        "TESSERACT_PATH": "tesseract_path",
        "LEGAL_CORPUS_PATH": "legal_corpus_path",
        "EMBEDDING_MODEL_PATH": "embedding_model_path",
        "GEMINI_API_KEY": "gemini_api_key",
        "GEMINI_MODEL": "gemini_model",
        "QUESTION_WEIGHTS": "question_weights",
        "DRAFT_FONT_PATH": "draft_font_path",
        "ACADEMIC_DISCOVERY": "academic_discovery",
        "GEMINI_TIMEOUT_SECONDS": "gemini_timeout_seconds",
    }
    return Settings.model_validate({
        field: values[key] for key, field in environment_keys.items() if values.get(key) is not None
    })

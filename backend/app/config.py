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
        public_root = (ROOT / "frontend").resolve()
        if any(path.is_relative_to(public_root) for path in (self.database_path, self.private_storage_path)):
            raise ValueError("The database and private storage must be outside the frontend directory")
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
    }
    return Settings.model_validate({
        field: values[key] for key, field in environment_keys.items() if values.get(key) is not None
    })

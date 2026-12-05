from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app

WRITE_HEADER = {"X-LegalCase-Request": "1"}


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        environment="test",
        jwt_secret="test-only-0123456789-abcdefghij-ABCDE",
        database_path=tmp_path / "cases.sqlite3",
        private_storage_path=tmp_path / "private",
    )


@pytest.fixture
def client(settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), headers=WRITE_HEADER) as connection:
        yield connection

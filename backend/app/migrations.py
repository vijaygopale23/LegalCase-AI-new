from sqlalchemy import Engine

from .models.workspace import WorkbenchCache

SCHEMA_VERSION = 3


def migrate(engine: Engine) -> None:
    # Acquire the SQLite writer lock before inspecting or creating tables.
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        current = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
        if current > SCHEMA_VERSION:
            raise RuntimeError("The database was created by a newer version of LegalCase-AI.")
        if current < SCHEMA_VERSION:
            # Existing tables remain intact. New tables hold sharing scopes, reviews, revisions and graphs.
            WorkbenchCache.metadata.create_all(connection)
            connection.exec_driver_sql(f"PRAGMA user_version = {SCHEMA_VERSION}")

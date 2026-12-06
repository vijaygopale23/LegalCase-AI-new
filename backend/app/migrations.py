from sqlalchemy import Engine

from .db import Base

SCHEMA_VERSION = 2


def migrate(engine: Engine) -> None:
    # Acquire the SQLite writer lock before inspecting or creating tables.
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        current = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
        if current > SCHEMA_VERSION:
            raise RuntimeError("The database was created by a newer version of LegalCase-AI.")
        if current < SCHEMA_VERSION:
            # The Phase 1 schema (version 0) is kept verbatim. Phase 2 adds tables only.
            Base.metadata.create_all(connection)
            connection.exec_driver_sql(f"PRAGMA user_version = {SCHEMA_VERSION}")

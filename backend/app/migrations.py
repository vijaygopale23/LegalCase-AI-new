from sqlalchemy import Engine

from .models import Case

SCHEMA_VERSION = 15


def migrate(engine: Engine) -> None:
    # Acquire the SQLite writer lock before inspecting or creating tables.
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        current = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
        if current > SCHEMA_VERSION:
            raise RuntimeError("The database was created by a newer version of LegalCase-AI.")
        Case.metadata.create_all(connection)
        if current < 14:
            columns = connection.exec_driver_sql("PRAGMA table_info(resolution_preferences)").mappings()
            if not any(column["name"] == "alternatives" for column in columns):
                connection.exec_driver_sql(
                    "ALTER TABLE resolution_preferences ADD COLUMN alternatives JSON NOT NULL DEFAULT '[]'"
                )
        if current < SCHEMA_VERSION:
            connection.exec_driver_sql(f"PRAGMA user_version = {SCHEMA_VERSION}")

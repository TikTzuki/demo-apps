"""Alembic environment for cv-hub.

Two ways in:
  * app.migrate passes its own connection in config.attributes["connection"]: it already holds
    the advisory lock (Postgres) and has foreign keys off (SQLite). Normal path.
  * the alembic CLI, for authoring (`revision --autogenerate`, `check`): builds its own engine
    from the app's settings.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import settings
from app.database import Base
import app.models  # noqa: F401  (registers every table on Base.metadata)

config = context.config
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _configure(connection, transactional_ddl: bool | None = None) -> None:
    context.configure(
        connection=connection,
        transactional_ddl=transactional_ddl,
        target_metadata=Base.metadata,
        # SQLite can't ALTER most things; batch mode rebuilds the table instead.
        render_as_batch=connection.dialect.name == "sqlite",
        compare_type=True,
        # Off by default; without it autogenerate can't see server defaults drift
        # (cvs.status had DEFAULT 'pending' only where 001.sql was run by hand).
        compare_server_default=True,
    )


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        # True even on SQLite: app.migrate's engine runs all DDL inside its own BEGIN.
        _configure(connection, transactional_ddl=True)
        # The caller owns the transaction and commits it (app.migrate).
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(settings.DATABASE_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("offline (--sql) mode isn't set up for cv-hub")
run_migrations_online()

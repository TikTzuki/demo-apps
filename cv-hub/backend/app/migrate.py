"""Schema migrations for cv-hub: the one entry point every environment uses.

    python -m app.migrate          # Kubernetes PreSync Job, or by hand
    migrate()                      # app startup, when MIGRATE_ON_STARTUP (desktop, compose)

What it does, in order, on ONE connection:
  1. Postgres: take a session advisory lock, so two migrators (two pods, a Job plus a manual
     run) never apply the same revision twice. The second one waits, then finds nothing to do.
     SQLite: turn foreign keys off, because batch migrations rebuild tables and dropping the old
     table with foreign keys on cascade-deletes every child row.
  2. Adopt a pre-Alembic database: one create_all built (it has the tables but no
     alembic_version). Add any of the columns that used to be added by hand or by the old
     startup code, then stamp it at the baseline revision 0001.
  3. alembic upgrade head.
  4. Commit, unlock.

The adoption step is frozen on purpose. It describes the schema as it was when Alembic arrived,
not the current models, so later model changes can't leak into it: those go in a revision.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
import sqlite3

from sqlalchemy import Connection, Engine, create_engine, event, inspect, pool, text
from sqlalchemy.engine import make_url

from app.config import settings

log = logging.getLogger("cvhub.migrate")

BACKEND_DIR = Path(__file__).resolve().parent.parent
BASELINE = "0001"
# Any fixed bigint, unique among the apps sharing a Postgres server. Only cv-hub's migrators use it.
LOCK_KEY = 72_016_001

# The tables every pre-Alembic database has (create_all ran on every start).
_BASELINE_TABLES = {"departments", "job_descriptions", "cvs", "cv_reviews", "cv_jd_matches"}
# Columns added after the first release, by apply_inline_migrations or migrations/001_*.sql.
# A database can have any subset of them. `status` needs a default: it's NOT NULL and the table
# may already have rows.
_LATER_COLUMNS = [
    ("departments", "sheet_id", "VARCHAR(100)"),
    ("departments", "last_synced_at", "TIMESTAMP"),
    ("cvs", "status_updated_at", "TIMESTAMP"),
    ("cvs", "last_synced_at", "TIMESTAMP"),
    ("cvs", "status", "VARCHAR(20) NOT NULL DEFAULT 'pending'"),
    ("cv_jd_matches", "matched_items", "TEXT"),
]


def alembic_config(connection: Connection | None = None) -> Config:
    # Paths from this file, not the working directory: the Job, the desktop sidecar and
    # uvicorn all start in different places.
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["configure_logger"] = False  # keep the app's logging setup
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _adopt_if_legacy(conn: Connection) -> bool:
    tables = set(inspect(conn).get_table_names())
    if "alembic_version" in tables or not (tables & _BASELINE_TABLES):
        return False  # already managed, or empty (the baseline revision will create everything)

    missing = _BASELINE_TABLES - tables
    if missing:
        # Not a shape create_all ever produced. Refuse rather than guess.
        raise RuntimeError(f"pre-Alembic database is missing tables {sorted(missing)}; fix by hand")

    log.info("pre-Alembic database found: adopting it at revision %s", BASELINE)
    for table, column, ddl in _LATER_COLUMNS:
        existing = {c["name"] for c in inspect(conn).get_columns(table)}
        if column not in existing:
            log.info("  adding %s.%s", table, column)
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
    command.stamp(alembic_config(conn), BASELINE)
    return True


def _head() -> str:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def _backup_sqlite_if_behind(conn: Connection, url: str) -> None:
    """Desktop installs: copy the file before changing it. SQLite batch migrations rebuild tables
    in steps, and a crash between them can't always be rolled back."""
    path = make_url(url).database
    if not path or path == ":memory:" or not Path(path).exists():
        return
    current = MigrationContext.configure(conn).get_current_revision()
    if current == _head():
        return
    backup = Path(f"{path}.pre-{current or 'alembic'}.bak")
    if not backup.exists():
        # sqlite3's online backup API: a consistent copy, and it runs outside our transaction.
        src, dst = sqlite3.connect(path), sqlite3.connect(backup)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        log.info("backed up %s to %s", path, backup)


def _migration_engine(url: str) -> Engine:
    # A private engine, not the app's: no pooled connection comes back with a lock or with
    # foreign keys switched off, and the app's "foreign_keys=ON" connect hook isn't attached.
    engine = create_engine(url, poolclass=pool.NullPool)
    if engine.dialect.name == "sqlite":
        # Python's sqlite3 driver, by default, opens a transaction only before INSERT/UPDATE/
        # DELETE: every CREATE/ALTER/DROP commits on its own. A migration that fails halfway
        # then leaves added columns and an EMPTY alembic_version behind, and the next start
        # can neither adopt nor upgrade. SQLite itself does transactional DDL; SQLAlchemy's
        # documented recipe: the driver stops managing transactions, we emit BEGIN ourselves.
        @event.listens_for(engine, "connect")
        def _connect(dbapi_conn, _record):
            dbapi_conn.isolation_level = None
            # Must be set outside a transaction, i.e. here, before the first BEGIN.
            dbapi_conn.execute("PRAGMA foreign_keys=OFF")

        @event.listens_for(engine, "begin")
        def _begin(conn):
            conn.exec_driver_sql("BEGIN")
    return engine


def migrate(database_url: str | None = None) -> None:
    url = database_url or settings.DATABASE_URL
    engine = _migration_engine(url)
    try:
        with engine.connect() as conn:
            pg = conn.dialect.name == "postgresql"
            if pg:
                log.info("waiting for the migration lock")
                conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": LOCK_KEY})
            else:
                if conn.exec_driver_sql("PRAGMA foreign_keys").scalar() != 0:
                    raise RuntimeError("could not turn SQLite foreign keys off; refusing to migrate")
            conn.commit()  # session lock / pragma stay; start the migration on a clean transaction
            if not pg:
                _backup_sqlite_if_behind(conn, url)
            try:
                _adopt_if_legacy(conn)
                command.upgrade(alembic_config(conn), "head")
                if not pg:
                    broken = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                    if broken:
                        raise RuntimeError(f"foreign key violations after migrating: {broken[:5]}")
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            finally:
                if pg:
                    # Best effort: if the connection died (a Patroni failover), the lock died
                    # with the session, and an error here would hide the real one.
                    try:
                        conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
                        conn.commit()
                    except Exception:
                        log.warning("could not release the migration lock; the session end does")
        log.info("database at revision %s", current_revision(url))
    finally:
        engine.dispose()


def current_revision(database_url: str | None = None) -> str | None:
    engine = create_engine(database_url or settings.DATABASE_URL, poolclass=pool.NullPool)
    try:
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()


def assert_at_head(database_url: str | None = None) -> None:
    """For MIGRATE_ON_STARTUP=false: refuse to serve against a schema OLDER than the code.

    A revision this build doesn't know is NEWER: the Job already migrated for the next release
    and this is an old pod restarting mid-rollout, or a rollback to the previous image.
    Migrations are backward compatible (expand/contract, see MIGRATIONS.md), so that starts,
    with a warning. Refusing it would turn every rollback into an outage.
    """
    script = ScriptDirectory.from_config(alembic_config())
    head = script.get_current_head()
    current = current_revision(database_url)
    if current == head:
        return
    known = {rev.revision for rev in script.walk_revisions()}
    if current is not None and current not in known:
        log.warning("database is at %s, newer than this build (%s): starting anyway", current, head)
        return
    raise RuntimeError(
        f"database is at revision {current}, this build needs {head}. "
        "Run `python -m app.migrate` (in Kubernetes: the PreSync migration Job)."
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        migrate()
    except Exception:
        log.exception("migration failed")
        sys.exit(1)

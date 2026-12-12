"""Migrations: fresh installs and every pre-Alembic schema end up identical, with data intact.

    pip install pytest && pytest tests/                       # SQLite only
    CVHUB_TEST_PG=postgresql+psycopg://postgres:postgres@localhost:5432/postgres pytest tests/
        # + Postgres; needs CREATE DATABASE rights. Throwaway server only: it creates and drops
        #   databases named cvhub_test_*.

tests/legacy/ holds the schemas (with a few rows) that databases had before Alembic, dumped from
the pre-Alembic code: `current` = what create_all built last, `oldest` = before the six later
columns, `pg_sql001` = oldest plus migrations/001_*.sql run by hand. They are frozen on purpose;
never regenerate them from today's models.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

import app.models  # noqa: F401
from app.database import Base
from app.migrate import alembic_config, assert_at_head, current_revision, migrate
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parent.parent
LEGACY = Path(__file__).resolve().parent / "legacy"
PG_ADMIN = os.environ.get("CVHUB_TEST_PG")
HEAD = ScriptDirectory.from_config(alembic_config()).get_current_head()

CASES = [("sqlite", n) for n in ("empty", "current", "oldest")] + [
    ("postgresql", n) for n in ("empty", "current", "oldest", "sql001")
]


@pytest.fixture
def make_db(tmp_path):
    """make_db(dialect, fixture) -> URL of a new database loaded with that legacy fixture."""
    created = []

    def _make(dialect: str, name: str) -> str:
        if dialect == "sqlite":
            url = f"sqlite:///{tmp_path / f'{name}-{uuid.uuid4().hex[:6]}.db'}"
            if name != "empty":
                eng = create_engine(url)
                with eng.connect() as c:
                    c.connection.driver_connection.executescript((LEGACY / f"sqlite_{name}.sql").read_text())
                eng.dispose()
            return url
        if not PG_ADMIN:
            pytest.skip("CVHUB_TEST_PG not set")
        db = f"cvhub_test_{uuid.uuid4().hex[:10]}"
        admin = create_engine(PG_ADMIN, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f"CREATE DATABASE {db}"))
        admin.dispose()
        created.append(db)
        url = make_url(PG_ADMIN).set(database=db).render_as_string(hide_password=False)
        if name != "empty":
            eng = create_engine(url)
            with eng.begin() as c:
                c.exec_driver_sql((LEGACY / f"pg_{name}.sql").read_text())
            eng.dispose()
        return url

    yield _make
    if created:
        admin = create_engine(PG_ADMIN, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            for db in created:
                c.execute(text(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)"))
        admin.dispose()


def schema(url: str) -> dict:
    """Everything about the schema that matters, normalised so two databases can be compared."""
    eng = create_engine(url)
    insp = inspect(eng)
    out = {}
    for t in sorted(insp.get_table_names()):
        if t == "alembic_version":
            continue
        out[t] = {
            # Sorted: columns added later by ALTER sit at the end of the table, which doesn't matter.
            "columns": sorted((c["name"], str(c["type"]), c["nullable"], (c["default"] or "").split("::")[0])
                              for c in insp.get_columns(t)),
            "pk": insp.get_pk_constraint(t)["constrained_columns"],
            "fks": sorted((tuple(f["constrained_columns"]), f["referred_table"], f["options"].get("ondelete"))
                          for f in insp.get_foreign_keys(t)),
            "uniques": sorted((u["name"], tuple(u["column_names"])) for u in insp.get_unique_constraints(t)),
            "fk_names": sorted(str(f["name"]) for f in insp.get_foreign_keys(t)),
            "indexes": sorted((i["name"], tuple(i["column_names"]), bool(i["unique"]))
                              for i in insp.get_indexes(t)),
        }
    eng.dispose()
    return out


def model_diff(url: str) -> list:
    """What `alembic check` would report: differences between the models and the database."""
    eng = create_engine(url)
    with eng.connect() as c:
        ctx = MigrationContext.configure(c, opts={"compare_type": True, "compare_server_default": True})
        diff = compare_metadata(ctx, Base.metadata)
    eng.dispose()
    return diff


@pytest.mark.parametrize("dialect,name", CASES, ids=[f"{d}-{n}" for d, n in CASES])
def test_every_starting_point_converges(make_db, dialect, name):
    url = make_db(dialect, name)
    migrate(url)

    assert current_revision(url) == HEAD
    assert model_diff(url) == []
    assert schema(url) == schema(_fresh(make_db, dialect))

    if name != "empty":  # data survives, including child rows of the table 0002 rebuilds on SQLite
        eng = create_engine(url)
        with eng.connect() as c:
            counts = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar()
                      for t in ("departments", "job_descriptions", "cvs", "cv_jd_matches")}
            status = c.execute(text("SELECT status FROM cvs WHERE id = 1")).scalar()
        eng.dispose()
        assert counts == {"departments": 1, "job_descriptions": 1, "cvs": 1, "cv_jd_matches": 1}
        assert status == ("pending" if name == "oldest" else "passed")

    migrate(url)  # second run is a no-op
    assert current_revision(url) == HEAD


def _fresh(make_db, dialect):
    url = make_db(dialect, "empty")
    migrate(url)
    return url


def test_status_default_works_in_the_database(make_db):
    url = make_db("sqlite", "current")
    migrate(url)
    eng = create_engine(url)
    with eng.begin() as c:  # raw insert without status: only works with the server default (0002)
        c.execute(text("INSERT INTO cvs (id, filename, original_filename, department_id, uploaded_at, file_path)"
                       " VALUES (2, 'b.pdf', 'b.pdf', 1, '2025-01-02', '/u/b.pdf')"))
        assert c.execute(text("SELECT status FROM cvs WHERE id = 2")).scalar() == "pending"
    eng.dispose()


def test_assert_at_head_refuses_an_unmigrated_database(make_db):
    url = make_db("sqlite", "current")
    with pytest.raises(RuntimeError, match="needs"):
        assert_at_head(url)
    migrate(url)
    assert_at_head(url)


def test_assert_at_head_lets_old_code_start_on_a_newer_schema(make_db, caplog):
    """Rollback / old pod restarting mid-rollout: the Job already migrated past this build."""
    url = make_db("sqlite", "empty")
    migrate(url)
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = '9999_from_the_future'"))
    eng.dispose()
    assert_at_head(url)  # no exception
    assert "newer than this build" in caplog.text


def test_sqlite_is_backed_up_before_migrating(make_db):
    url = make_db("sqlite", "oldest")
    migrate(url)
    path = Path(make_url(url).database)
    backup = path.with_name(path.name + ".pre-alembic.bak")
    assert backup.exists()
    eng = create_engine(f"sqlite:///{backup}")
    with eng.connect() as c:  # the backup is the untouched legacy database
        assert "alembic_version" not in inspect(c).get_table_names()
        assert c.execute(text("SELECT count(*) FROM cv_jd_matches")).scalar() == 1
    eng.dispose()


@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
def test_a_failed_migration_leaves_nothing_behind(make_db, monkeypatch, dialect):
    """Crash after adoption, stamp and every revision ran, before the commit: all of it must roll
    back (SQLite included: its driver autocommits DDL unless app.migrate takes over BEGIN)."""
    import app.migrate as m
    url = make_db(dialect, "oldest")
    before = schema(url)
    real_upgrade = m.command.upgrade

    def upgrade_then_crash(*args, **kwargs):
        real_upgrade(*args, **kwargs)
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(m.command, "upgrade", upgrade_then_crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        migrate(url)
    monkeypatch.undo()

    assert current_revision(url) is None
    eng = create_engine(url)
    assert "alembic_version" not in inspect(eng).get_table_names()
    eng.dispose()
    assert schema(url) == before  # not one added column survived

    migrate(url)  # and the next start adopts it normally
    assert current_revision(url) == HEAD
    assert model_diff(url) == []


@pytest.mark.parametrize("name", ["empty", "oldest"])
def test_concurrent_migrators_on_postgres(make_db, name):
    """Two `python -m app.migrate` at once (two pods, or a Job plus a manual run)."""
    url = make_db("postgresql", name)
    env = {**os.environ, "DATABASE_URL": url}
    procs = [subprocess.Popen([sys.executable, "-m", "app.migrate"], cwd=BACKEND, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
             for _ in range(2)]
    outs = [p.communicate(timeout=120)[0] for p in procs]
    assert [p.returncode for p in procs] == [0, 0], "\n---\n".join(outs)
    assert current_revision(url) == HEAD
    assert model_diff(url) == []

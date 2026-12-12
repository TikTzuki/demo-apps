"""SQLite only: rebuild pre-Alembic tables into the shape a fresh install has

Databases that create_all built on SQLite (the desktop app) differ from fresh ones in two ways
that matter to later migrations, while Postgres needs nothing:
  * their constraints have no names (`UNIQUE (name)`), so a future
    `batch.drop_constraint("departments_name_key")` would fail on exactly those installs;
  * columns the old startup code added are declared TIMESTAMP, not DATETIME. Same storage in
    SQLite, but Alembic reports it as a type change forever.
Each affected table is rebuilt once with the naming convention applied. Tables that are already
fine (every fresh install) are skipped. Data is copied as-is; app.migrate has foreign keys off,
so dropping the old table doesn't cascade.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# A copy, not an import of app.database's: a released revision must not change when app code does.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "%(table_name)s_%(column_0_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ["departments", "job_descriptions", "cvs", "cv_reviews", "cv_jd_matches"]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    insp = sa.inspect(bind)
    for table in TABLES:
        unnamed = any(c["name"] is None for c in
                      insp.get_unique_constraints(table) + insp.get_foreign_keys(table))
        timestamps = [c for c in insp.get_columns(table) if str(c["type"]) == "TIMESTAMP"]
        if not unnamed and not timestamps:
            continue
        with op.batch_alter_table(table, recreate="always",
                                  naming_convention=NAMING_CONVENTION) as batch:
            for c in timestamps:
                batch.alter_column(c["name"], type_=sa.DateTime(),
                                   existing_type=sa.TIMESTAMP(), existing_nullable=c["nullable"])


def downgrade() -> None:
    pass  # nothing to undo: the rebuilt tables are what 0001 would have created

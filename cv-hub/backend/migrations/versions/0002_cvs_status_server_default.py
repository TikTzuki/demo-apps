"""cvs.status: DEFAULT 'pending' in the database on every install

Before Alembic, only databases where someone ran migrations/001_*.sql by hand had a database-side
default; ones create_all built had it in Python only. This makes them all the same.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # On SQLite this rebuilds `cvs` (batch mode). That is only safe because app.migrate
    # turns foreign keys off first: with them on, dropping the old `cvs` would cascade-delete
    # every cv_reviews and cv_jd_matches row.
    with op.batch_alter_table("cvs") as batch:
        batch.alter_column(
            "status", existing_type=sa.String(length=20), existing_nullable=False,
            server_default="pending",
        )


def downgrade() -> None:
    with op.batch_alter_table("cvs") as batch:
        batch.alter_column(
            "status", existing_type=sa.String(length=20), existing_nullable=False,
            server_default=None,
        )

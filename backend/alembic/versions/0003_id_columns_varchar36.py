"""Give the id columns Sane's type, varchar(36), so the models and schema agree.

On SQLite, users.role and landmarks.kind also become varchar(20) with their
CHECK constraints, as on Postgres.

The Drizzle schema made every id plain ``text``. The models (Sane's
``String(36)``) never matched, which ``alembic check`` caught. Ids are UUIDs or
short demo ids, so nothing is cut; the upgrade stops with a clear message if any
id is longer than 36 characters.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ID = sa.String(36)

# table -> id-like columns (users.id first: the others point at it)
COLUMNS: dict[str, tuple[str, ...]] = {
    "users": ("id",),
    "landmarks": ("id", "user_id"),
    "invites": ("id", "invited_by", "accepted_by_user_id"),
    "auth_sessions": ("user_id",),
}


def _check_lengths() -> None:
    bind = op.get_bind()
    for table, cols in COLUMNS.items():
        for col in cols:
            too_long = bind.execute(
                sa.text(f"SELECT count(*) FROM {table} WHERE length({col}) > 36")
            ).scalar()
            if too_long:
                raise RuntimeError(
                    f"{too_long} row(s) in {table}.{col} are longer than 36 characters; "
                    "fix them before running this migration"
                )


# On SQLite, 0002 left these two as text with no CHECK; Postgres already has both.
SQLITE_ENUMS: dict[str, tuple[str, str]] = {
    "users": ("role", "role IN ('admin', 'member')"),
    "landmarks": ("kind", "kind IN ('home', 'rally', 'person', 'place')"),
}


def upgrade() -> None:
    _check_lengths()
    sqlite = op.get_bind().dialect.name == "sqlite"
    for table, cols in COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for col in cols:
                batch.alter_column(col, type_=ID, existing_type=sa.Text())
            if sqlite and table in SQLITE_ENUMS:
                enum_col, check = SQLITE_ENUMS[table]
                batch.alter_column(enum_col, type_=sa.String(20), existing_type=sa.Text())
                batch.create_check_constraint(enum_col, check)


def downgrade() -> None:
    for table, cols in reversed(COLUMNS.items()):
        with op.batch_alter_table(table) as batch:
            for col in cols:
                batch.alter_column(col, type_=sa.Text(), existing_type=ID)

"""Adopt the schema the Next.js app created with drizzle-kit push.

On an existing database every table is already there and this does nothing. On
a fresh one it creates the same tables, so 0002 has one starting point.

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    pg = bind.dialect.name == "postgresql"
    have = set(sa.inspect(bind).get_table_names())

    if pg:
        role = postgresql.ENUM("admin", "member", name="role", create_type=False)
        kind = postgresql.ENUM(
            "home", "rally", "person", "place", name="landmark_kind", create_type=False
        )
        role.create(bind, checkfirst=True)
        kind.create(bind, checkfirst=True)
    else:
        role = sa.Text()
        kind = sa.Text()

    now = sa.text("CURRENT_TIMESTAMP")

    if "users" not in have:
        op.create_table(
            "users",
            sa.Column("id", sa.Text(), primary_key=True),
            sa.Column("name", sa.Text()),
            sa.Column("email", sa.Text(), unique=True),
            sa.Column("email_verified", sa.DateTime()),
            sa.Column("image", sa.Text()),
            sa.Column("role", role, nullable=False, server_default="member"),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now),
        )
    if "accounts" not in have:
        op.create_table(
            "accounts",
            sa.Column(
                "user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("type", sa.Text(), nullable=False),
            sa.Column("provider", sa.Text(), nullable=False),
            sa.Column("provider_account_id", sa.Text(), nullable=False),
            sa.Column("refresh_token", sa.Text()),
            sa.Column("access_token", sa.Text()),
            sa.Column("expires_at", sa.Integer()),
            sa.Column("token_type", sa.Text()),
            sa.Column("scope", sa.Text()),
            sa.Column("id_token", sa.Text()),
            sa.Column("session_state", sa.Text()),
            sa.PrimaryKeyConstraint("provider", "provider_account_id"),
        )
    if "sessions" not in have:
        op.create_table(
            "sessions",
            sa.Column("session_token", sa.Text(), primary_key=True),
            sa.Column(
                "user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("expires", sa.DateTime(), nullable=False),
        )
    if "verification_tokens" not in have:
        op.create_table(
            "verification_tokens",
            sa.Column("identifier", sa.Text(), nullable=False),
            sa.Column("token", sa.Text(), nullable=False),
            sa.Column("expires", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("identifier", "token"),
        )
    if "invites" not in have:
        op.create_table(
            "invites",
            sa.Column("id", sa.Text(), primary_key=True),
            sa.Column("email", sa.Text(), nullable=False),
            sa.Column("invited_by", sa.Text(), sa.ForeignKey("users.id", ondelete="SET NULL")),
            sa.Column("accepted_at", sa.DateTime()),
            sa.Column(
                "accepted_by_user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="SET NULL")
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now),
        )
    if "landmarks" not in have:
        op.create_table(
            "landmarks",
            sa.Column("id", sa.Text(), primary_key=True),
            sa.Column(
                "user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("name", sa.Text(), nullable=False),
            sa.Column("kind", kind, nullable=False, server_default="place"),
            sa.Column("lat", sa.Float(precision=53), nullable=False),
            sa.Column("lng", sa.Float(precision=53), nullable=False),
            sa.Column("notes", sa.Text()),
            sa.Column("shared", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=now),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=now),
        )


def downgrade() -> None:
    # Never drop the app's data on a downgrade; 0001 only ever adopts tables.
    pass

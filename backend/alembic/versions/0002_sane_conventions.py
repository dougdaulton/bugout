"""Move to Sane's conventions: tenant/persona columns, timezone-aware timestamps,
plain-text enums with CHECK constraints, and server-side sessions.

Existing landmarks land in the standalone scope (BUGOUT_TENANT_ID /
BUGOUT_PERSONA_ID, default ``local`` / ``default``). The Auth.js tables
(accounts, sessions, verification_tokens) are left in place, unused, so nothing
is lost; drop them once the Python sign-in has run in production for a while.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02
"""

from __future__ import annotations

import os

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)


def _pg() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _to_timestamptz(table: str, *columns: str) -> None:
    for col in columns:
        op.execute(
            f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE timestamptz '
            f"USING \"{col}\" AT TIME ZONE 'UTC'"
        )


def upgrade() -> None:
    tenant = os.environ.get("BUGOUT_TENANT_ID", "local")
    persona = os.environ.get("BUGOUT_PERSONA_ID", "default")
    now = sa.text("CURRENT_TIMESTAMP")
    pg = _pg()

    # users: role enum -> varchar + CHECK, updated_at, tz timestamps
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("updated_at", TZ, nullable=False, server_default=now))
    if pg:
        op.execute("ALTER TABLE users ALTER COLUMN role DROP DEFAULT")
        op.execute("ALTER TABLE users ALTER COLUMN role TYPE varchar(20) USING role::text")
        op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'member'")
        op.create_check_constraint("role", "users", "role IN ('admin', 'member')")
        _to_timestamptz("users", "email_verified", "created_at")

    # landmarks: tenant + persona, kind enum -> varchar + CHECK, tz timestamps
    with op.batch_alter_table("landmarks") as b:
        b.add_column(sa.Column("tenant_id", sa.String(100), nullable=False, server_default=tenant))
        b.add_column(
            sa.Column("persona_id", sa.String(100), nullable=False, server_default=persona)
        )
    with op.batch_alter_table("landmarks") as b:
        # Sane leaves scoping to the app, not a column default.
        b.alter_column("tenant_id", server_default=None)
        b.alter_column("persona_id", server_default=None)
    op.create_index("ix_landmarks_tenant_id_persona_id", "landmarks", ["tenant_id", "persona_id"])
    op.create_index("ix_landmarks_user_id", "landmarks", ["user_id"])
    if pg:
        op.execute("ALTER TABLE landmarks ALTER COLUMN kind DROP DEFAULT")
        op.execute("ALTER TABLE landmarks ALTER COLUMN kind TYPE varchar(20) USING kind::text")
        op.execute("ALTER TABLE landmarks ALTER COLUMN kind SET DEFAULT 'place'")
        op.create_check_constraint(
            "kind", "landmarks", "kind IN ('home', 'rally', 'person', 'place')"
        )
        _to_timestamptz("landmarks", "created_at", "updated_at")
        _to_timestamptz("invites", "accepted_at", "created_at")
        op.execute("DROP TYPE IF EXISTS role")
        op.execute("DROP TYPE IF EXISTS landmark_kind")

    op.create_index("ix_invites_email", "invites", ["email"])

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "user_id", sa.Text(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("user_agent", sa.String(500)),
        sa.Column("ip_address", sa.String(45)),
        sa.Column("created_at", TZ, nullable=False, server_default=now),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

    op.create_table(
        "magic_link_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", TZ, nullable=False),
        sa.Column("used_at", TZ),
        sa.Column("created_at", TZ, nullable=False, server_default=now),
    )
    op.create_index("ix_magic_link_tokens_email", "magic_link_tokens", ["email"])


def downgrade() -> None:
    op.drop_table("magic_link_tokens")
    op.drop_table("auth_sessions")
    op.drop_index("ix_invites_email", table_name="invites")
    op.drop_index("ix_landmarks_user_id", table_name="landmarks")
    op.drop_index("ix_landmarks_tenant_id_persona_id", table_name="landmarks")
    with op.batch_alter_table("landmarks") as b:
        b.drop_column("persona_id")
        b.drop_column("tenant_id")
    with op.batch_alter_table("users") as b:
        b.drop_column("updated_at")
    # Column types stay text/timestamptz; the Next.js app reads them fine.

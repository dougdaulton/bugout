"""Bugout's tables in the bugout schema.

Revision ID: 0001
Revises:
Create Date: 2026-12-03

The baseline of Bugout's own track. Sane's track runs first (``python -m
sane_core.cli db upgrade``), so ``sane.tenants``, which landmarks point at,
already exists. Ids are UUIDv7 strings from the app.

A database from before Bugout ran on Sane keeps its tables in ``public``.
This migration refuses to run on one, so a redeploy can't come up with empty
tables beside the old ones. Such a database isn't upgraded in place: upgrade a
new, empty database and bring the old rows into it with the import script
(``python -m app.cli import-legacy``, docs/Import_Legacy.md). ``app.cli``
checks for the old tables before Sane's track runs, too.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


OLD_TABLES_MESSAGE = (
    "This database still holds Bugout's tables from before Sane (public.landmarks). "
    "Upgrade a new, empty database instead and bring the old rows into it with the "
    "import script (python -m app.cli import-legacy, docs/Import_Legacy.md)."
)


def _refuse_old_layout() -> None:
    if op.get_context().as_sql:  # offline (--sql): nothing to look at
        return
    found = op.get_bind().scalar(sa.text("SELECT to_regclass('public.landmarks')"))
    if found is not None:
        raise RuntimeError(OLD_TABLES_MESSAGE)


def upgrade() -> None:
    _refuse_old_layout()
    op.create_table(
        "magic_link_tokens",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_magic_link_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_magic_link_tokens_token_hash")),
        schema="bugout",
    )
    op.create_index(
        op.f("ix_magic_link_tokens_email"),
        "magic_link_tokens",
        ["email"],
        unique=False,
        schema="bugout",
    )
    op.create_table(
        "users",
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("email_verified", sa.DateTime(timezone=True), nullable=True),
        sa.Column("image", sa.Text(), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('admin', 'member')", name=op.f("ck_users_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        schema="bugout",
    )
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["bugout.users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
        schema="bugout",
    )
    op.create_index(
        op.f("ix_auth_sessions_user_id"),
        "auth_sessions",
        ["user_id"],
        unique=False,
        schema="bugout",
    )
    op.create_table(
        "invites",
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("invited_by", sa.String(length=36), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["bugout.users.id"],
            name=op.f("fk_invites_accepted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["bugout.users.id"],
            name=op.f("fk_invites_invited_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        schema="bugout",
    )
    op.create_index("ix_invites_email", "invites", ["email"], unique=False, schema="bugout")
    op.create_table(
        "landmarks",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("lat", sa.Float(precision=53), nullable=False),
        sa.Column("lng", sa.Float(precision=53), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("shared", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persona_id", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["sane.tenants.id"],
            name=op.f("fk_landmarks_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["bugout.users.id"],
            name=op.f("fk_landmarks_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_landmarks")),
        schema="bugout",
    )
    op.create_index(
        "ix_landmarks_tenant_id_persona_id",
        "landmarks",
        ["tenant_id", "persona_id"],
        unique=False,
        schema="bugout",
    )
    op.create_index("ix_landmarks_user_id", "landmarks", ["user_id"], unique=False, schema="bugout")


def downgrade() -> None:
    op.drop_index("ix_landmarks_user_id", table_name="landmarks", schema="bugout")
    op.drop_index("ix_landmarks_tenant_id_persona_id", table_name="landmarks", schema="bugout")
    op.drop_table("landmarks", schema="bugout")
    op.drop_index("ix_invites_email", table_name="invites", schema="bugout")
    op.drop_table("invites", schema="bugout")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions", schema="bugout")
    op.drop_table("auth_sessions", schema="bugout")
    op.drop_table("users", schema="bugout")
    op.drop_index(
        op.f("ix_magic_link_tokens_email"), table_name="magic_link_tokens", schema="bugout"
    )
    op.drop_table("magic_link_tokens", schema="bugout")

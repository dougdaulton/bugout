"""Members are Sane users: drop Bugout's own users, invites and sign-in tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03

Sign-in, users and invites move onto sane-core: a member is a ``sane.users``
row with a membership in Bugout's group, an invite is a ``sane.invites`` row,
and sessions and sign-in links are Sane's. ``landmarks.user_id`` now points at
``sane.users.id``.

Nothing moves across here. 0001 refuses a database from before Sane, so the
tables dropped here were made empty by 0001; a database that holds Bugout's
old rows goes through the import script, which maps its users and invites onto
Sane's.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("fk_landmarks_user_id_users"), "landmarks", schema="bugout", type_="foreignkey"
    )
    op.drop_index("ix_invites_email", table_name="invites", schema="bugout")
    op.drop_table("invites", schema="bugout")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions", schema="bugout")
    op.drop_table("auth_sessions", schema="bugout")
    op.drop_index(
        op.f("ix_magic_link_tokens_email"), table_name="magic_link_tokens", schema="bugout"
    )
    op.drop_table("magic_link_tokens", schema="bugout")
    op.drop_table("users", schema="bugout")
    op.create_foreign_key(
        op.f("fk_landmarks_user_id_users"),
        "landmarks",
        "users",
        ["user_id"],
        ["id"],
        source_schema="bugout",
        referent_schema="sane",
        ondelete="CASCADE",
    )


def downgrade() -> None:
    # Bugout's own tables come back empty, so landmarks can't keep pointing at
    # Sane users: downgrade a database whose landmarks are gone, or not at all.
    op.drop_constraint(
        op.f("fk_landmarks_user_id_users"), "landmarks", schema="bugout", type_="foreignkey"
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
    op.create_foreign_key(
        op.f("fk_landmarks_user_id_users"),
        "landmarks",
        "users",
        ["user_id"],
        ["id"],
        source_schema="bugout",
        referent_schema="bugout",
        ondelete="CASCADE",
    )

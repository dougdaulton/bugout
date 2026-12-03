"""ORM tables in the ``bugout`` schema (see alembic/versions)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TenantScopedMixin, TimestampMixin, UUIDMixin, new_uuid, utcnow


class UserRow(Base, UUIDMixin, TimestampMixin):
    """Members. Not tenant-scoped: like Sane's ``users``, identity sits above tenancy."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'member')", name="role"),)

    name: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text, unique=True)
    email_verified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    image: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")


class InviteRow(Base, UUIDMixin):
    """The admin's allowlist. Instance-level, so not tenant-scoped."""

    __tablename__ = "invites"

    email: Mapped[str] = mapped_column(Text, nullable=False)
    invited_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey(UserRow.id, ondelete="SET NULL")
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey(UserRow.id, ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class LandmarkRow(Base, UUIDMixin, TimestampMixin, TenantScopedMixin):
    """A pin on the map. Owned by a group: ``tenant_id`` points at ``sane.tenants``."""

    __tablename__ = "landmarks"
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey(UserRow.id, ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="place")
    lat: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    lng: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    # Shared landmarks (admin-created) show on every member's map.
    shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class SessionRow(Base):
    """Server-side sessions (Sane's model): only a SHA-256 of the token is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey(UserRow.id, ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class MagicLinkRow(Base):
    """Single-use email sign-in tokens, stored hashed (Sane's model)."""

    __tablename__ = "magic_link_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


Index("ix_landmarks_user_id", LandmarkRow.user_id)
Index("ix_invites_email", InviteRow.email)

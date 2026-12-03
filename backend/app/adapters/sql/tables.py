"""ORM tables in the ``bugout`` schema (see alembic/versions).

People are Sane's: a landmark's ``user_id`` is a real foreign key to
``sane.users`` and its ``tenant_id`` one to ``sane.tenants``. Members and
invites are Sane's ``memberships`` and ``invites`` in Bugout's group.
"""

from __future__ import annotations

from sane_core.auth.models import User
from sqlalchemy import Boolean, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TenantScopedMixin, TimestampMixin, UUIDMixin


class LandmarkRow(Base, UUIDMixin, TimestampMixin, TenantScopedMixin):
    """A pin on the map. Owned by a group: ``tenant_id`` points at ``sane.tenants``."""

    __tablename__ = "landmarks"
    # The column itself, not a "users.id" string, so it resolves from Bugout's
    # own metadata (sane_core.migrations).
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey(User.id, ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="place")
    lat: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    lng: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    # Shared landmarks (admin-created) show on every member's map.
    shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


Index("ix_landmarks_user_id", LandmarkRow.user_id)

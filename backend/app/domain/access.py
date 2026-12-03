"""Who may sign in, what role they get, and the admin's invite list."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .errors import AdminRequired, BugoutError, ValidationFailed
from .models import Invite, Member, Principal, Role
from .ports import InviteRepository, MemberRepository

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AccessDenied(BugoutError):
    slug = "access_denied"
    status = 403


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class AccessPolicy:
    """Allowlist gate: the owner, ALLOWED_EMAILS, existing members, or a pending invite."""

    owner_email: str | None = None
    allowed_emails: frozenset[str] = field(default_factory=frozenset)

    def is_owner(self, email: str | None) -> bool:
        return bool(self.owner_email) and normalize_email(email) == normalize_email(
            self.owner_email
        )

    def is_preapproved(self, email: str | None) -> bool:
        e = normalize_email(email)
        return bool(e) and (self.is_owner(e) or e in self.allowed_emails)

    def initial_role(self, email: str | None) -> Role:
        return "admin" if self.is_owner(email) else "member"


class AccessService:
    def __init__(
        self, members: MemberRepository, invites: InviteRepository, policy: AccessPolicy
    ) -> None:
        self.members = members
        self.invites = invites
        self.policy = policy

    async def may_sign_in(self, email: str | None) -> bool:
        e = normalize_email(email)
        if not e:
            return False
        if self.policy.is_preapproved(e):
            return True
        if await self.members.find_by_email(e):
            return True
        return await self.invites.find_pending(e) is not None

    async def sign_in(
        self, email: str | None, *, name: str | None = None, image: str | None = None
    ) -> Principal:
        """Resolve (or create) the member for a verified email, or raise AccessDenied."""
        e = normalize_email(email)
        if not await self.may_sign_in(e):
            raise AccessDenied(
                "That account isn't on the invite list yet", key="bugout.error.access_denied"
            )
        member = await self.members.find_by_email(e)
        if member is None:
            member = await self.members.create(
                email=e, name=name, image=image, role=self.policy.initial_role(e)
            )
        invite = await self.invites.find_pending(e)
        if invite is not None:
            await self.invites.accept(invite.id, member.id)
        return member


class InviteService:
    def __init__(self, members: MemberRepository, invites: InviteRepository) -> None:
        self.members = members
        self.invites = invites

    @staticmethod
    def _require_admin(principal: Principal) -> None:
        if not principal.is_admin:
            raise AdminRequired("Admins only", key="bugout.error.admins_only")

    async def add(self, admin: Principal, email: str) -> Invite | None:
        """Pre-approve an email. Returns None if it is already a member or invited."""
        self._require_admin(admin)
        e = normalize_email(email)
        if not EMAIL_RE.match(e):
            raise ValidationFailed(
                "That doesn't look like an email address", key="bugout.error.invalid_email"
            )
        if await self.members.find_by_email(e) or await self.invites.exists(e):
            return None
        return await self.invites.add(email=e, invited_by=admin.id)

    async def remove(self, admin: Principal, invite_id: str) -> None:
        self._require_admin(admin)
        if invite_id:
            await self.invites.remove(invite_id)

    async def overview(self, admin: Principal) -> tuple[list[Invite], list[Member]]:
        self._require_admin(admin)
        invites = await self.invites.list_all()
        members = await self.members.list_members()
        return [i for i in invites if i.accepted_at is None], members

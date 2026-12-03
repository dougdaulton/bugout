"""Who is a member of Bugout's group, what role they get, and the admin's invite list.

Signing in is the sign-in provider's job (Sane). This decides what a
signed-in account may do here: a member of Bugout's group may use Bugout, and
an account that isn't one yet joins on its first visit, with a proved email,
when sign-up is open, when its email is pre-approved (the owner, the
allowlist), or when it holds an open invite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .errors import AdminRequired, BugoutError, ValidationFailed
from .models import Account, Invite, Member, Principal, Role
from .ports import InviteRepository, MemberRepository

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class NotAMember(BugoutError):
    """Signed in, but not a member of Bugout's group (and not invited)."""

    slug = "not_a_member"
    status = 403


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class AccessPolicy:
    """Who joins on a first visit: anyone (open sign-up), or the pre-approved.

    Pre-approved means the owner, listed addresses, or addresses at listed
    domains. With ``open_signup`` every proved email is welcome as a member.
    """

    owner_email: str | None = None
    allowed_emails: frozenset[str] = field(default_factory=frozenset)
    allowed_domains: frozenset[str] = field(default_factory=frozenset)
    open_signup: bool = False

    def is_owner(self, email: str | None) -> bool:
        return bool(self.owner_email) and normalize_email(email) == normalize_email(
            self.owner_email
        )

    def is_preapproved(self, email: str | None) -> bool:
        e = normalize_email(email)
        if not e:
            return False
        if self.is_owner(e) or e in self.allowed_emails:
            return True
        _local, at, domain = e.rpartition("@")
        return bool(at) and domain in self.allowed_domains

    def admits_newcomer(self, email: str | None) -> bool:
        """Whether an account that never had a membership may join."""
        return bool(normalize_email(email)) and (self.open_signup or self.is_preapproved(email))

    def initial_role(self, email: str | None) -> Role:
        return "admin" if self.is_owner(email) else "member"


class AccessService:
    def __init__(
        self, members: MemberRepository, invites: InviteRepository, policy: AccessPolicy
    ) -> None:
        self.members = members
        self.invites = invites
        self.policy = policy

    async def join(self, account: Account) -> Principal:
        """The account as a member of Bugout's group, joining it if it may.

        An approved member is let in as they are. Otherwise, with a proved
        email: an open invite lets them (back) in with the invite's role; an
        account that never had a membership joins when sign-up is open or its
        email is pre-approved, as admin if it is the owner's. The owner may
        also come back after being removed; anyone else who was removed needs a
        new invite, open sign-up or not. Anyone else is ``NotAMember``.
        """
        current = await self.members.membership(account.id)
        if current is not None and current.status == "approved":
            return self._principal(account, current.role)
        email = normalize_email(account.email)
        if not (account.email_verified and email):
            raise NotAMember(
                "This account isn't a member of this Bugout", key="bugout.error.not_a_member"
            )
        invite = await self.invites.claim(email, account.id)
        if invite is not None:
            await self.members.add(account.id, invite.role, invited_by=invite.invited_by)
            return self._principal(account, invite.role)
        if self.policy.is_owner(email) or (current is None and self.policy.admits_newcomer(email)):
            role = self.policy.initial_role(email)
            await self.members.add(account.id, role)
            return self._principal(account, role)
        raise NotAMember(
            "This account isn't on the invite list yet", key="bugout.error.not_invited"
        )

    @staticmethod
    def _principal(account: Account, role: Role) -> Principal:
        return Principal(id=account.id, email=account.email, name=account.name, role=role)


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
        return await self.invites.list_open(), await self.members.list_members()

"""The auth boundary. The rest of the API only knows "who is this?", never which provider.

Swapping Supabase for Clerk or Cognito means writing another AuthVerifier; nothing that
uses Identity changes.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Identity:
    """Who made the request, as proven by a verified token."""

    subject: str  # the provider's stable user id (JWT "sub"), stored as users.auth_provider_id
    email: str | None


class AuthError(Exception):
    """The token is missing, malformed, expired, forged or for someone else. Always a 401."""


class AuthVerifier(Protocol):
    async def verify(self, token: str) -> Identity: ...

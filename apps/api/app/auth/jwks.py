"""Verify JWTs signed with asymmetric keys published at a JWKS URL (Supabase, Clerk, ...).

How it works:
1. Read the token's header (unverified) to learn which key signed it: the "kid".
2. Look the kid up in our cache of the provider's public keys; fetch the JWKS if needed.
3. Verify the signature with that public key, then check exp, aud and iss.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import jwt

from app.auth.verifier import AuthError, Identity

# Only asymmetric algorithms. "none" and HS256 are rejected outright, which blocks
# algorithm-confusion attacks (a forged token that claims a weaker algorithm).
ALLOWED_ALGORITHMS = ("ES256", "RS256")

JwksFetcher = Callable[[], Awaitable[dict[str, Any]]]


def http_jwks_fetcher(url: str) -> JwksFetcher:
    async def fetch() -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.json()

    return fetch


class JwksVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        fetch_jwks: JwksFetcher,
        cache_ttl_s: float = 600,
        min_refresh_interval_s: float = 30,
        leeway_s: float = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.issuer = issuer
        self.audience = audience
        self._fetch_jwks = fetch_jwks
        self._ttl = cache_ttl_s
        self._min_refresh = min_refresh_interval_s
        self._leeway = leeway_s
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None
        self._lock = asyncio.Lock()

    async def verify(self, token: str) -> Identity:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise AuthError("malformed token") from e

        alg, kid = header.get("alg"), header.get("kid")
        if alg not in ALLOWED_ALGORITHMS:
            raise AuthError(f"algorithm {alg!r} is not accepted")
        if not kid:
            raise AuthError("token has no key id")

        key = await self._key_for(kid)
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[alg],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self._leeway,  # tolerate small clock differences between servers
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
        except jwt.ExpiredSignatureError as e:
            raise AuthError("token expired") from e
        except jwt.PyJWTError as e:
            raise AuthError(f"invalid token: {e}") from e

        if claims.get("is_anonymous"):
            raise AuthError("anonymous sessions are not accepted")
        return Identity(subject=str(claims["sub"]), email=claims.get("email") or None)

    async def _key_for(self, kid: str) -> Any:
        if kid in self._keys and not self._stale():
            return self._keys[kid]
        async with self._lock:  # many requests at once trigger one fetch, not many
            # Refetch when the cache is old, or when we see an unknown kid (the provider
            # may have rotated keys). The unknown-kid case is rate-limited, so tokens
            # with made-up kids can't make us hammer the provider.
            if self._stale() or (kid not in self._keys and self._may_refetch_early()):
                await self._refresh()
        if kid not in self._keys:
            raise AuthError("unknown signing key")
        return self._keys[kid]

    def _age(self) -> float:
        return float("inf") if self._fetched_at is None else self._clock() - self._fetched_at

    def _stale(self) -> bool:
        return self._age() > self._ttl

    def _may_refetch_early(self) -> bool:
        return self._age() >= self._min_refresh

    async def _refresh(self) -> None:
        try:
            keyset = jwt.PyJWKSet.from_dict(await self._fetch_jwks())
        except (httpx.HTTPError, jwt.PyJWTError, ValueError) as e:
            if not self._keys:
                raise AuthError("could not load signing keys") from e
            # Provider briefly down: keep serving the cached keys, retry a bit later.
            self._fetched_at = self._clock() - self._ttl + self._min_refresh
            return
        self._keys = {k.key_id: k.key for k in keyset.keys if k.key_id}
        self._fetched_at = self._clock()


def supabase_verifier(supabase_url: str, audience: str = "authenticated") -> JwksVerifier:
    base = supabase_url.rstrip("/")
    return JwksVerifier(
        issuer=f"{base}/auth/v1",
        audience=audience,
        fetch_jwks=http_jwks_fetcher(f"{base}/auth/v1/.well-known/jwks.json"),
    )

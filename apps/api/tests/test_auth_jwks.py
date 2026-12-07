"""The token verifier, tested with real ES256 keys generated per test run."""

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from app.auth.jwks import JwksVerifier
from app.auth.verifier import AuthError

ISS = "https://demo.supabase.co/auth/v1"
AUD = "authenticated"


class Keys:
    """An EC key pair plus its public half in JWKS form."""

    def __init__(self, kid: str) -> None:
        self.kid = kid
        self.private = ec.generate_private_key(ec.SECP256R1())
        jwk = ECAlgorithm.to_jwk(self.private.public_key(), as_dict=True)
        self.jwk = {**jwk, "kid": kid, "alg": "ES256", "use": "sig"}

    def token(self, **overrides: Any) -> str:
        now = int(time.time())
        claims = {"sub": "user-123", "email": "a@example.com", "aud": AUD, "iss": ISS,
                  "iat": now, "exp": now + 3600, **overrides}  # fmt: skip
        return jwt.encode(claims, self.private, algorithm="ES256", headers={"kid": self.kid})


class FakeProvider:
    """Stands in for the JWKS URL. Counts fetches; can rotate keys or go down."""

    def __init__(self, *keys: Keys) -> None:
        self.keys = list(keys)
        self.fetches = 0
        self.down = False

    async def fetch(self) -> dict[str, Any]:
        self.fetches += 1
        if self.down:
            raise ValueError("provider unavailable")
        return {"keys": [k.jwk for k in self.keys]}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make(provider: FakeProvider, clock: Clock | None = None) -> JwksVerifier:
    return JwksVerifier(
        issuer=ISS, audience=AUD, fetch_jwks=provider.fetch, clock=clock or Clock(),
        cache_ttl_s=600, min_refresh_interval_s=30,
    )  # fmt: skip


# --- the happy path ---------------------------------------------------------------------
async def test_valid_token_gives_identity() -> None:
    k = Keys("k1")
    identity = await make(FakeProvider(k)).verify(k.token())
    assert identity.subject == "user-123"
    assert identity.email == "a@example.com"


async def test_keys_are_cached_between_requests() -> None:
    k = Keys("k1")
    provider = FakeProvider(k)
    verifier = make(provider)
    for _ in range(5):
        await verifier.verify(k.token())
    assert provider.fetches == 1


# --- every way a token can be bad -------------------------------------------------------
@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"exp": int(time.time()) - 120}, "expired"),
        ({"aud": "someone-else"}, "invalid token"),
        ({"iss": "https://evil.example.com/auth/v1"}, "invalid token"),
        ({"is_anonymous": True}, "anonymous"),
    ],
)
async def test_bad_claims_are_rejected(overrides: dict[str, Any], message: str) -> None:
    k = Keys("k1")
    with pytest.raises(AuthError, match=message):
        await make(FakeProvider(k)).verify(k.token(**overrides))


async def test_token_signed_by_attacker_key_with_real_kid_is_rejected() -> None:
    real, attacker = Keys("k1"), Keys("k1")  # attacker reuses the real kid
    with pytest.raises(AuthError, match="invalid token"):
        await make(FakeProvider(real)).verify(attacker.token())


async def test_alg_none_is_rejected() -> None:
    k = Keys("k1")
    forged = jwt.encode({"sub": "admin", "aud": AUD, "iss": ISS}, "", algorithm="none",
                        headers={"kid": "k1"})  # fmt: skip
    with pytest.raises(AuthError, match="not accepted"):
        await make(FakeProvider(k)).verify(forged)


async def test_hs256_is_rejected_even_with_a_valid_looking_token() -> None:
    """Algorithm confusion: an HS256 token 'signed' with the public key as the secret."""
    k = Keys("k1")
    secret = "public-key-used-as-hmac-secret!!"
    forged = jwt.encode({"sub": "admin", "aud": AUD, "iss": ISS}, secret,
                        algorithm="HS256", headers={"kid": "k1"})  # fmt: skip
    with pytest.raises(AuthError, match="not accepted"):
        await make(FakeProvider(k)).verify(forged)


@pytest.mark.parametrize("garbage", ["", "not-a-jwt", "a.b.c"])
async def test_malformed_tokens_are_rejected(garbage: str) -> None:
    with pytest.raises(AuthError):
        await make(FakeProvider(Keys("k1"))).verify(garbage)


# --- key rotation and provider outages --------------------------------------------------
async def test_rotated_key_is_picked_up_by_refetching() -> None:
    old, new = Keys("old"), Keys("new")
    provider, clock = FakeProvider(old), Clock()
    verifier = make(provider, clock)
    await verifier.verify(old.token())

    provider.keys = [old, new]  # the provider rotates in a new key
    clock.now += 31  # past the early-refetch limit
    assert (await verifier.verify(new.token())).subject == "user-123"
    assert provider.fetches == 2


async def test_unknown_kids_cannot_make_us_hammer_the_provider() -> None:
    k = Keys("k1")
    provider = FakeProvider(k)
    verifier = make(provider)
    await verifier.verify(k.token())
    for i in range(20):  # attacker sends tokens with made-up kids
        with pytest.raises(AuthError, match="unknown signing key"):
            await verifier.verify(Keys(f"fake-{i}").token())
    assert provider.fetches == 1  # all within the 30s window: no extra fetches


async def test_cached_keys_keep_working_while_provider_is_down() -> None:
    k = Keys("k1")
    provider, clock = FakeProvider(k), Clock()
    verifier = make(provider, clock)
    await verifier.verify(k.token())

    provider.down = True
    clock.now += 601  # cache is stale, refetch fails
    assert (await verifier.verify(k.token())).subject == "user-123"


async def test_no_keys_at_all_is_an_auth_error_not_a_crash() -> None:
    provider = FakeProvider(Keys("k1"))
    provider.down = True
    with pytest.raises(AuthError, match="could not load signing keys"):
        await make(provider).verify(Keys("k1").token())

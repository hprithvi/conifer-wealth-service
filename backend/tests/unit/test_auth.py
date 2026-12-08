import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from conifer.api.auth import TokenVerifier

ISSUER = "https://example.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def token(key=KEY, **overrides) -> str:
    claims = {"sub": "user-123", "email": "a@example.com", "aud": "authenticated", "iss": ISSUER,
              "exp": int(time.time()) + 300}
    claims.update(overrides)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm="ES256")


verifier = TokenVerifier(ISSUER, key_for_token=lambda _t: KEY.public_key())


def test_valid_token_returns_user():
    user = verifier.verify(token())
    assert user.id == "user-123" and user.email == "a@example.com"


@pytest.mark.parametrize("bad", [
    {"exp": int(time.time()) - 10},  # expired
    {"aud": "anon"},  # wrong audience
    {"iss": "https://evil.example/auth/v1"},  # wrong issuer
    {"sub": None},  # no subject
])
def test_bad_claims_rejected(bad):
    with pytest.raises(HTTPException) as e:
        verifier.verify(token(**bad))
    assert e.value.status_code == 401


def test_wrong_signing_key_rejected():
    with pytest.raises(HTTPException):
        verifier.verify(token(key=OTHER_KEY))


def test_unsigned_token_rejected():
    unsigned = jwt.encode({"sub": "x", "aud": "authenticated", "iss": ISSUER,
                           "exp": int(time.time()) + 300}, None, algorithm="none")
    with pytest.raises(HTTPException):
        verifier.verify(unsigned)


def test_hs256_token_rejected():
    forged = jwt.encode({"sub": "x", "aud": "authenticated", "iss": ISSUER,
                         "exp": int(time.time()) + 300},
                        "guessable-secret-of-32-bytes-len!", algorithm="HS256")
    with pytest.raises(HTTPException):
        verifier.verify(forged)

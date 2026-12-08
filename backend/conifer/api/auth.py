"""Verify Supabase access tokens on protected routes.

The browser logs in with Supabase (email OTP) and sends its access token as a Bearer header.
The token's signature is checked against Supabase's public keys (JWKS), along with its expiry,
issuer and audience. No shared secret is needed on the server.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ALGORITHMS = ["ES256", "RS256"]
AUDIENCE = "authenticated"

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str | None


class TokenVerifier:
    def __init__(self, issuer: str, key_for_token: Callable[[str], object]):
        self.issuer = issuer
        self.key_for_token = key_for_token

    def verify(self, token: str) -> CurrentUser:
        try:
            key = self.key_for_token(token)
            claims = jwt.decode(token, key=key, algorithms=ALGORITHMS, audience=AUDIENCE,
                                issuer=self.issuer, options={"require": ["exp", "sub", "iss", "aud"]})
        except jwt.PyJWTError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc
        return CurrentUser(id=claims["sub"], email=claims.get("email"))


@lru_cache
def get_verifier() -> TokenVerifier:
    from conifer.config import get_settings

    base = get_settings().supabase_url.rstrip("/")
    jwks = jwt.PyJWKClient(f"{base}/auth/v1/.well-known/jwks.json", cache_keys=True)
    return TokenVerifier(issuer=f"{base}/auth/v1",
                         key_for_token=lambda t: jwks.get_signing_key_from_jwt(t).key)


def require_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),  # noqa: B008
    verifier: TokenVerifier = Depends(get_verifier),  # noqa: B008
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    return verifier.verify(creds.credentials)

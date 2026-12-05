"""Fail-closed OIDC JWT authentication for C2 doctor-only operations."""

from __future__ import annotations

from typing import Any, Protocol
from urllib.parse import urlparse

import jwt

from medscribe.api.c2 import AuthenticationError
from medscribe.storage import DoctorPrincipal


class SigningKeyResolver(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


class OIDCJWTAuthenticator:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        role_claim: str = "roles",
        key_resolver: SigningKeyResolver | None = None,
    ):
        issuer_url = urlparse(issuer)
        jwks = urlparse(jwks_url)
        if (
            issuer_url.scheme != "https"
            or not issuer_url.netloc
            or not audience
            or jwks.scheme != "https"
            or not jwks.netloc
        ):
            raise ValueError("OIDC issuer and JWKS URL must use HTTPS and audience must be set")
        self.issuer = issuer
        self.audience = audience
        self.role_claim = role_claim
        self._key_resolver = key_resolver or jwt.PyJWKClient(jwks_url)

    def authenticate(self, access_token: str) -> DoctorPrincipal:
        try:
            signing_key = self._key_resolver.get_signing_key_from_jwt(access_token)
            claims = jwt.decode(
                access_token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["exp", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthenticationError("OIDC token verification failed") from exc

        subject = claims.get("sub")
        roles = claims.get(self.role_claim, [])
        if not isinstance(subject, str) or not subject:
            raise AuthenticationError("OIDC token has no subject")
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
            raise AuthenticationError("OIDC token roles claim is invalid")
        return DoctorPrincipal(subject=subject, roles=tuple(roles))

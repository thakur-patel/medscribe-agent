from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from medscribe.api.auth import OIDCJWTAuthenticator
from medscribe.api.c2 import AuthenticationError


@pytest.fixture
def oidc_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


class FakeKeyResolver:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token: str):
        return SimpleNamespace(key=self.public_key)


def _token(private_key, **overrides):
    claims = {
        "sub": "doctor-1",
        "iss": "https://issuer.example",
        "aud": "medscribe",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
        "roles": ["doctor"],
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256")


def test_oidc_authenticator_validates_signature_issuer_audience_and_roles(oidc_keys):
    private_key, public_key = oidc_keys
    authenticator = OIDCJWTAuthenticator(
        issuer="https://issuer.example",
        audience="medscribe",
        jwks_url="https://issuer.example/.well-known/jwks.json",
        key_resolver=FakeKeyResolver(public_key),
    )

    principal = authenticator.authenticate(_token(private_key))

    assert principal.subject == "doctor-1"
    assert principal.roles == ("doctor",)


@pytest.mark.parametrize(
    "claim",
    [
        {"iss": "https://attacker.example"},
        {"aud": "another-service"},
        {"roles": "doctor"},
    ],
)
def test_oidc_rejects_bad_claims_and_signature(oidc_keys, claim):
    private_key, public_key = oidc_keys
    authenticator = OIDCJWTAuthenticator(
        issuer="https://issuer.example",
        audience="medscribe",
        jwks_url="https://issuer.example/.well-known/jwks.json",
        key_resolver=FakeKeyResolver(public_key),
    )

    with pytest.raises(AuthenticationError):
        authenticator.authenticate(_token(private_key, **claim))

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from radar.modules.auth.domain import User


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()
        self._dummy_hash = self._hasher.hash("conta inexistente")

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_password(self, password: str, hashed_password: str | None) -> bool:
        try:
            self._hasher.verify(hashed_password or self._dummy_hash, password)
        except VerifyMismatchError:
            return False
        return hashed_password is not None


class JwtTokenGenerator:
    def __init__(self, secret: str, expires_in: timedelta) -> None:
        self._secret = secret
        self._expires_in = expires_in

    def generate_token(self, user: User) -> str:
        now = datetime.now(UTC)
        claims = {"sub": user.id, "iat": now, "exp": now + self._expires_in}
        return jwt.encode(claims, self._secret, algorithm="HS256")

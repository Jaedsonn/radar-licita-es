from typing import Protocol

from radar.modules.auth.domain import User


class UserRepository(Protocol):
    async def get_user_by_email(self, email: str) -> User | None: ...


class PasswordHasher(Protocol):
    def hash_password(self, password: str) -> str: ...

    def verify_password(self, password: str, hashed_password: str | None) -> bool:
        """Sem hash (conta inexistente), devolve `False` no mesmo tempo de um hash real."""
        ...


class TokenGenerator(Protocol):
    def generate_token(self, user: User) -> str: ...

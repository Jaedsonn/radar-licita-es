from typing import Protocol

from radar.auth.domain import User


class UserRepository(Protocol):
    def get_user_by_email(self, email: str) -> User:
        ...

class PasswordHasher(Protocol):
    def hash_password(self, password: str) -> str:
        ...
    
    def verify_password(self, password: str, hashed_password: str) -> bool:
        ...

class TokenGenerator(Protocol):
    def generate_token(self, user: User) -> str:
        ...

    
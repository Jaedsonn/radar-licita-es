from dataclasses import dataclass, field


class InvalidCredentials(Exception):
    """E-mail inexistente ou senha errada, sem dizer qual dos dois."""


@dataclass
class User:
    id: str
    username: str
    email: str
    hashed_password: str = field(repr=False)

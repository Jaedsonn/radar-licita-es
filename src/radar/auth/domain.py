from dataclasses import dataclass, field


@dataclass
class User:
    id: str
    username: str
    email: str
    hashed_password: str = field(repr=False)

import asyncio

from radar.modules.auth.domain import InvalidCredentials
from radar.modules.auth.ports import PasswordHasher, TokenGenerator, UserRepository


class LoginUseCase:
    def __init__(
        self,
        user_repository: UserRepository,
        password_hasher: PasswordHasher,
        token_generator: TokenGenerator,
    ) -> None:
        self.user_repository = user_repository
        self.password_hasher = password_hasher
        self.token_generator = token_generator

    async def execute(self, email: str, password: str) -> str:
        user = await self.user_repository.get_user_by_email(email)

        # O hash é pesado para a CPU: em outra thread, não trava as outras requisições.
        password_matches = await asyncio.to_thread(
            self.password_hasher.verify_password,
            password,
            user.hashed_password if user else None,
        )

        if user is None or not password_matches:
            raise InvalidCredentials

        return self.token_generator.generate_token(user)

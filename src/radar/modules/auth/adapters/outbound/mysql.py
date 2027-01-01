from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from radar.modules.auth.domain import User


class MySQLUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_email(self, email: str) -> User | None:
        stmt = text(
            "SELECT id, username, email, hashed_password FROM users WHERE email = :email"
        )

        result = await self.session.execute(stmt, {"email": email})
        row = result.fetchone()
        if row:
            return User(
                id=row.id,
                username=row.username,
                email=row.email,
                hashed_password=row.hashed_password,
            )
        return None

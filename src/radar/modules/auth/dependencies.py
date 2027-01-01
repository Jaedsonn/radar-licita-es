"""Monta os casos de uso do módulo com os adapters reais."""

from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from radar.modules.auth.adapters.outbound.mysql import MySQLUserRepository
from radar.modules.auth.adapters.outbound.security import (
    Argon2PasswordHasher,
    JwtTokenGenerator,
)
from radar.modules.auth.ports import PasswordHasher, TokenGenerator, UserRepository
from radar.modules.auth.use_cases.login import LoginUseCase
from radar.shared.config import get_settings
from radar.shared.database import get_db


def get_user_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserRepository:
    return MySQLUserRepository(session)


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return Argon2PasswordHasher()


@lru_cache
def get_token_generator() -> TokenGenerator:
    settings = get_settings()
    return JwtTokenGenerator(
        secret=settings.jwt_secret.get_secret_value(),
        expires_in=timedelta(minutes=settings.jwt_expires_minutes),
    )


def get_login_use_case(
    user_repository: Annotated[UserRepository, Depends(get_user_repository)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    token_generator: Annotated[TokenGenerator, Depends(get_token_generator)],
) -> LoginUseCase:
    return LoginUseCase(user_repository, password_hasher, token_generator)


LoginUseCaseDep = Annotated[LoginUseCase, Depends(get_login_use_case)]

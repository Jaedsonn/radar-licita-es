from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from radar.modules.auth.dependencies import LoginUseCaseDep
from radar.modules.auth.domain import InvalidCredentials

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=255)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/login")  # rota pública
async def login(body: LoginRequest, use_case: LoginUseCaseDep) -> LoginResponse:
    try:
        token = await use_case.execute(body.email, body.password)
    except InvalidCredentials:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "E-mail ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    return LoginResponse(access_token=token)

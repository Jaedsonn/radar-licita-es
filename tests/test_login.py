from collections.abc import Iterator
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from radar.main import app
from radar.modules.auth.adapters.outbound.security import (
    Argon2PasswordHasher,
    JwtTokenGenerator,
)
from radar.modules.auth.dependencies import get_token_generator, get_user_repository
from radar.modules.auth.domain import User

SEGREDO = "segredo-de-mentira-so-para-os-testes"
VALIDADE = timedelta(minutes=30)


class RepositorioEmMemoria:
    def __init__(self, *usuarios: User) -> None:
        self._usuarios = {usuario.email: usuario for usuario in usuarios}

    async def get_user_by_email(self, email: str) -> User | None:
        return self._usuarios.get(email)


@pytest.fixture
def cliente() -> Iterator[TestClient]:
    ana = User(
        id="1",
        username="ana",
        email="ana@example.com",
        hashed_password=Argon2PasswordHasher().hash_password("senha-certa"),
    )
    app.dependency_overrides[get_user_repository] = lambda: RepositorioEmMemoria(ana)
    app.dependency_overrides[get_token_generator] = lambda: JwtTokenGenerator(
        SEGREDO, VALIDADE
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_login_certo_devolve_token_do_usuario(cliente: TestClient) -> None:
    resposta = cliente.post(
        "/auth/login", json={"email": "ana@example.com", "password": "senha-certa"}
    )

    assert resposta.status_code == 200
    assert resposta.json()["token_type"] == "bearer"
    dados = jwt.decode(resposta.json()["access_token"], SEGREDO, algorithms=["HS256"])
    assert dados["sub"] == "1"
    assert dados["exp"] - dados["iat"] == VALIDADE.total_seconds()


def test_senha_errada_e_conta_inexistente_respondem_igual(cliente: TestClient) -> None:
    senha_errada = cliente.post(
        "/auth/login", json={"email": "ana@example.com", "password": "outra"}
    )
    conta_inexistente = cliente.post(
        "/auth/login", json={"email": "bia@example.com", "password": "senha-certa"}
    )

    assert senha_errada.status_code == conta_inexistente.status_code == 401
    assert senha_errada.json() == conta_inexistente.json()


@pytest.mark.parametrize(
    "corpo",
    [
        {"email": "ana@example.com"},
        {"email": "ana@example.com", "password": ""},
        {"email": "sem-arroba", "password": "senha-certa"},
    ],
)
def test_corpo_invalido_e_recusado(cliente: TestClient, corpo: dict[str, str]) -> None:
    assert cliente.post("/auth/login", json=corpo).status_code == 422


def test_sem_hash_a_senha_nunca_confere() -> None:
    hasher = Argon2PasswordHasher()

    assert not hasher.verify_password("conta inexistente", None)

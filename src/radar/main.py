"""Única entrada da API: cria o app e liga os módulos."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from radar.modules.auth.adapters.inbound.http import router as auth_router
from radar.shared.database import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Criar o engine aqui faz a configuração errada impedir a subida, não a requisição.
    engine = get_engine()
    yield
    await engine.dispose()


app = FastAPI(title="Radar API", version="1.0.0", lifespan=lifespan)
app.include_router(auth_router)


@app.get("/saude", tags=["operação"])  # rota pública
async def saude() -> dict[str, str]:
    """Diz só que o processo está vivo; por isso não consulta o banco."""
    return {"status": "ok"}

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from radar.auth.api import router as auth_router
from radar.config.database import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Criar o engine aqui faz a configuração errada impedir a subida, não a requisição.
    engine = get_engine()
    yield
    await engine.dispose()


app = FastAPI(title="Radar API", version="1.0.0", lifespan=lifespan)
app.include_router(auth_router)

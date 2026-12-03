from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from app.core.config import settings
from app.db.connection import open_pool, close_pool


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    open_pool()

    try:
        yield
    finally:
        close_pool()


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)
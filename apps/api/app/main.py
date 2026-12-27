import asyncio
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from typing import Literal, cast

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import load_settings
from app.discovery import router as discovery_router
from app.events import router as events_router
from app.identity import router
from app.team_requests import router as team_requests_router
from app.teams import router as teams_router

HEALTH_TIMEOUT_SECONDS = 3


class HealthOk(BaseModel):
    status: Literal["ok"]


class HealthUnavailable(BaseModel):
    status: Literal["unavailable"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = load_settings()
    try:
        db = create_async_engine(
            settings.database_url, pool_pre_ping=True, hide_parameters=True
        )
        cache = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
    except (ValueError, SQLAlchemyError, RedisError):
        raise ValueError("Проверьте настройки PostgreSQL и Redis.") from None

    try:
        app.state.db = db
        app.state.settings = settings
        app.state.cache = cache
        yield
    finally:
        await cache.aclose()
        await db.dispose()


app = FastAPI(title="CU-Around", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(events_router)
app.include_router(discovery_router)
app.include_router(teams_router)
app.include_router(team_requests_router)


async def ready(db: AsyncEngine, cache: Redis) -> bool:
    try:
        async with asyncio.timeout(HEALTH_TIMEOUT_SECONDS):
            async with db.connect() as connection:
                if await connection.scalar(text("SELECT 1")) != 1:
                    return False
            # redis-py shares the ping() signature between sync and async clients.
            return await cast(Awaitable[bool], cache.ping())
    except (OSError, SQLAlchemyError, RedisError):
        # Driver exceptions can contain connection details.
        return False


@app.get(
    "/health", response_model=HealthOk, responses={503: {"model": HealthUnavailable}}
)
async def health(request: Request, response: Response) -> HealthOk | JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if await ready(request.app.state.db, request.app.state.cache):
        response.headers.update(headers)
        return HealthOk(status="ok")
    return JSONResponse(
        status_code=503,
        content=HealthUnavailable(status="unavailable").model_dump(),
        headers=headers,
    )

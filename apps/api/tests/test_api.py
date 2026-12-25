import asyncio
import os
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app import main
from app.config import load_settings


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://cu@postgres:5432/cu")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    monkeypatch.setenv("REDIS_URL", "redis://redis/0")
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("TEST_AUTH", "false")


@pytest.fixture
def probes(
    local: None, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[AsyncMock, AsyncMock]]:
    db = MagicMock(dispose=AsyncMock())
    query = AsyncMock(return_value=1)
    db.connect.return_value.__aenter__.return_value.scalar = query
    cache = AsyncMock()
    cache.ping.return_value = True
    monkeypatch.setattr(main, "create_async_engine", MagicMock(return_value=db))
    monkeypatch.setattr(Redis, "from_url", MagicMock(return_value=cache))
    yield query, cache.ping
    db.dispose.assert_awaited_once()
    cache.aclose.assert_awaited_once()


def test_health(probes: tuple[AsyncMock, AsyncMock]) -> None:
    query, ping = probes
    with TestClient(main.app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"
    query.assert_awaited_once()
    assert str(query.call_args.args[0]) == "SELECT 1"
    ping.assert_awaited_once()


@pytest.mark.parametrize("dependency", ["postgres", "redis", "timeout"])
def test_unavailable(
    probes: tuple[AsyncMock, AsyncMock],
    dependency: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    query, ping = probes
    if dependency == "postgres":
        query.side_effect = SQLAlchemyError("private detail")
    elif dependency == "redis":
        ping.side_effect = RedisError("private detail")
    else:
        monkeypatch.setattr(main, "HEALTH_TIMEOUT_SECONDS", 0.01)

        async def slow_ping() -> bool:
            await asyncio.sleep(0.1)
            return True

        ping.side_effect = slow_ping

    with TestClient(main.app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert response.headers["cache-control"] == "no-store"
    assert "private detail" not in caplog.text


@pytest.mark.parametrize(
    ("demo", "auth", "message"),
    [
        ("true", "false", "запрещены"),
        ("false", "true", "запрещены"),
        ("false", "false", "заблокирован"),
    ],
)
def test_block_production(
    local: None, monkeypatch: pytest.MonkeyPatch, demo: str, auth: str, message: str
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_MODE", demo)
    monkeypatch.setenv("TEST_AUTH", auth)
    with pytest.raises(ValueError, match=message), TestClient(main.app):
        pytest.fail("Production startup must fail")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("APP_ENV", "prod"),
        ("TEST_AUTH", "true"),
        ("DEMO_MODE", "typo"),
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "postgresql+psycopg://cu:private@postgres/cu"),
        ("DATABASE_URL", "postgresql+psycopg://cu@postgres:private/cu"),
        ("POSTGRES_PASSWORD", ""),
        ("REDIS_URL", ""),
        ("REDIS_URL", "redis://redis:private"),
    ],
)
def test_invalid_config(
    local: None, monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key) as error:
        load_settings()
    assert "private" not in str(error.value)


def test_special_characters(local: None, monkeypatch: pytest.MonkeyPatch) -> None:
    password = "t@:/#%?$+%25"
    monkeypatch.setenv("POSTGRES_PASSWORD", password)
    settings = load_settings()
    url = settings.database_url
    assert url.password == password
    assert (url.username, url.host, url.port, url.database) == (
        "cu",
        "postgres",
        5432,
        "cu",
    )
    assert password not in repr(settings)
    assert password not in str(url)


@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="requires PostgreSQL and Redis"
)
def test_live_services() -> None:
    with TestClient(main.app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

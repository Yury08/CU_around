import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


@dataclass(frozen=True)
class Settings:
    database_url: URL = field(repr=False)
    redis_url: str = field(repr=False)
    demo: bool
    domain: str
    ttl: int
    attempts: int
    cooldown: int
    token: str = field(repr=False)


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    mode = env.get("APP_ENV", "local").strip().lower()
    flag = TypeAdapter(bool)
    try:
        demo = flag.validate_python(env.get("DEMO_MODE", "true"))
        test_auth = flag.validate_python(env.get("TEST_AUTH", "false"))
    except ValidationError:
        raise ValueError("Проверьте флаги DEMO_MODE и TEST_AUTH.") from None

    if mode == "production":
        if demo or test_auth:
            raise ValueError("В production запрещены DEMO_MODE и TEST_AUTH.")
        raise ValueError("Production заблокирован до настройки авторизации и секретов.")
    if mode != "local":
        raise ValueError("Поддерживается только APP_ENV=local.")
    if test_auth:
        raise ValueError("Используйте DEMO_MODE вместо TEST_AUTH.")

    try:
        url = make_url(env.get("DATABASE_URL", ""))
        if (
            url.drivername != "postgresql+psycopg"
            or not url.host
            or not url.username
            or not url.database
            or url.password is not None
            or url.query
            or (url.port is not None and not 1 <= url.port <= 65535)
        ):
            raise ValueError
    except (ArgumentError, ValueError):
        raise ValueError(
            "Проверьте DATABASE_URL. Передавайте пароль отдельно."
        ) from None
    password = env.get("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("Укажите POSTGRES_PASSWORD.")

    redis_url = env.get("REDIS_URL", "")
    try:
        parsed = urlsplit(redis_url)
        if (
            parsed.scheme not in ("redis", "rediss")
            or not parsed.hostname
            or parsed.port == 0
        ):
            raise ValueError
    except ValueError:
        raise ValueError("Проверьте REDIS_URL.") from None
    token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    if demo == bool(token):
        raise ValueError(
            "TELEGRAM_BOT_TOKEN обязателен только вне demo и запрещён в demo."
        )
    domain = env.get("EMAIL_DOMAIN", "edu.centraluniversity.ru").strip().lower()
    if not domain or not domain.isascii() or "." not in domain:
        raise ValueError("Проверьте EMAIL_DOMAIN.")

    def limit(name: str, default: int, maximum: int) -> int:
        try:
            value = int(env.get(name, str(default)))
            if 1 <= value <= maximum:
                return value
        except ValueError:
            pass
        raise ValueError(f"Проверьте {name}.")

    return Settings(
        url.set(password=password),
        redis_url,
        demo,
        domain,
        limit("CODE_TTL", 600, 1800),
        limit("CODE_ATTEMPTS", 5, 10),
        limit("CODE_COOLDOWN", 60, 600),
        token,
    )


@dataclass(frozen=True)
class MatchWeights:
    role: int = 5
    skill: int = 2
    goal: int = 3
    hours: int = 1

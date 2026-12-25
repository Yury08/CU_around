"""Pure P2 checks. No transport, persistence, logging or external services."""

import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass, field, replace
from urllib.parse import parse_qsl


class InvalidLaunch(ValueError):
    def __init__(self) -> None:
        super().__init__("Данные запуска недействительны. Откройте приложение заново.")


@dataclass(frozen=True)
class Launch:
    telegram_id: int = field(repr=False)
    replay_key: str = field(repr=False)


def verify_launch(raw: str, token: str, *, now: int) -> Launch:
    if not token.strip() or not raw or len(raw) > 16384:
        raise InvalidLaunch()
    if re.search(r"%(?![0-9A-Fa-f]{2})|[\r\n\x00]", raw):
        raise InvalidLaunch()
    try:
        pairs = parse_qsl(
            raw,
            keep_blank_values=True,
            strict_parsing=True,
            errors="strict",
            max_num_fields=32,
        )
        fields = dict(pairs)
        if len(pairs) != len(fields) or any(
            not re.fullmatch(r"[a-zA-Z0-9_]+", k) or re.search(r"[\r\n\x00]", v)
            for k, v in pairs
        ):
            raise InvalidLaunch()
        signature = fields.pop("hash")
        if not re.fullmatch("[0-9a-f]{64}", signature):
            raise InvalidLaunch()
        data = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
        expected = hmac.digest(secret, data.encode(), "sha256").hex()
        if not hmac.compare_digest(signature, expected):
            raise InvalidLaunch()
        date = fields["auth_date"]
        if not re.fullmatch("[0-9]{1,12}", date) or not -30 <= now - int(date) <= 300:
            raise InvalidLaunch()
        user = json.loads(fields["user"])
        if not isinstance(user, dict) or user.get("is_bot", False) is not False:
            raise InvalidLaunch()
        uid = user["id"]
        if type(uid) is not int or not 0 < uid < 2**52:
            raise InvalidLaunch()
        return Launch(uid, hashlib.sha256(signature.encode()).hexdigest())
    except (ValueError, KeyError, RecursionError):
        raise InvalidLaunch() from None


def normalize_email(address: str, domain: str) -> str:
    local, sep, host = address.strip().partition("@")
    if (
        not sep
        or not domain
        or not host.isascii()
        or host.lower() != domain.lower()
        or not re.fullmatch(r"[A-Za-z0-9_+.-]{1,64}", local)
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or not re.fullmatch(r"[A-Za-z0-9.-]+", host)
        or len(address) > 254
    ):
        raise ValueError("Укажите корпоративную почту.")
    return f"{local.lower()}@{host.lower()}"


def _digest(key: bytes, *parts: str) -> str:
    if len(key) < 32:
        raise ValueError("Не настроен ключ проверки.")
    data = json.dumps(parts, separators=(",", ":")).encode()
    return hmac.digest(key, data, "sha256").hex()


@dataclass(frozen=True)
class Challenge:
    nonce: str = field(repr=False)
    digest: str = field(repr=False)
    expires: int
    attempts: int = 5


def issue(
    key: bytes, subject: str, email: str, *, now: int, ttl: int = 600, attempts: int = 5
) -> tuple[Challenge, str]:
    nonce = secrets.token_hex(16)
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = _digest(key, subject, email, nonce, code)
    return Challenge(nonce, digest, now + ttl, attempts), code


def redeem(
    state: Challenge | None,
    key: bytes,
    subject: str,
    email: str,
    code: str,
    *,
    now: int,
) -> tuple[Challenge | None, bool]:
    """Caller must atomically persist the returned state even on rejection."""
    if state is None or now >= state.expires or state.attempts <= 0:
        return None, False
    if re.fullmatch("[0-9]{6}", code) and hmac.compare_digest(
        state.digest, _digest(key, subject, email, state.nonce, code)
    ):
        return None, True
    remaining = state.attempts - 1
    return (replace(state, attempts=remaining) if remaining else None), False

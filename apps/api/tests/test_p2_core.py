import hmac
import json
import unittest
from urllib.parse import urlencode

from app.p2_core import (
    Challenge,
    InvalidLaunch,
    issue,
    normalize_email,
    redeem,
    verify_launch,
)

NOW = 1_800_000_000
KEY = bytes(range(32))
TOKEN = "fixture"
EMAIL = "student@example.test"


def signed(uid: object = 42, date: int = NOW) -> str:
    user = json.dumps({"id": uid, "first_name": "А + Б"}, ensure_ascii=False)
    data = f"auth_date={date}\nquery_id=q\nuser={user}"
    secret = hmac.new(b"WebAppData", TOKEN.encode(), "sha256").digest()
    signature = hmac.new(secret, data.encode(), "sha256").hexdigest()
    return urlencode(dict(user=user, hash=signature, query_id="q", auth_date=date))


class LaunchTests(unittest.TestCase):
    def test_valid(self) -> None:
        raw = signed()
        result = verify_launch(raw, TOKEN, now=NOW)
        self.assertEqual(result.telegram_id, 42)
        self.assertEqual(
            result, verify_launch("&".join(reversed(raw.split("&"))), TOKEN, now=NOW)
        )

    def test_tampering(self) -> None:
        raw = signed()
        for bad in (
            raw.replace("query_id=q", "query_id=z"),
            raw + "&query_id=q",
            raw + "&bad=%GG",
            raw + "&bad=%0A",
            "",
            "hash=bad",
        ):
            with self.assertRaises(InvalidLaunch):
                verify_launch(bad, TOKEN, now=NOW)
        for token in ("", "other"):
            with self.assertRaises(InvalidLaunch):
                verify_launch(raw, token, now=NOW)

    def test_time(self) -> None:
        for delta in (-301, 31):
            with self.assertRaises(InvalidLaunch):
                verify_launch(signed(date=NOW + delta), TOKEN, now=NOW)

    def test_invalid_identity(self) -> None:
        for uid in (0, -1, True, 2**52, "42", None):
            with self.assertRaises(InvalidLaunch):
                verify_launch(signed(uid), TOKEN, now=NOW)


class CodeTests(unittest.TestCase):
    def test_domain(self) -> None:
        self.assertEqual(
            normalize_email(" Student@EXAMPLE.test ", "example.test"), EMAIL
        )
        for bad in (
            "a@sub.example.test",
            "a@example.test.com",
            "x@@example.test",
            "a..b@example.test",
            "а@example.test",
            "a\nb@example.test",
        ):
            with self.assertRaises(ValueError):
                normalize_email(bad, "example.test")

    def test_single_use(self) -> None:
        state, code = issue(KEY, "a", EMAIL, now=NOW)
        next_state, accepted = redeem(state, KEY, "a", EMAIL, code, now=NOW + 599)
        self.assertTrue(accepted)
        self.assertEqual(
            redeem(next_state, KEY, "a", EMAIL, code, now=NOW), (None, False)
        )

    def test_expired(self) -> None:
        state, code = issue(KEY, "a", EMAIL, now=NOW)
        self.assertEqual(
            redeem(state, KEY, "a", EMAIL, code, now=NOW + 600), (None, False)
        )

    def test_binding(self) -> None:
        state, code = issue(KEY, "a", EMAIL, now=NOW)
        self.assertFalse(redeem(state, KEY, "b", EMAIL, code, now=NOW)[1])
        self.assertFalse(
            redeem(state, KEY, "a", "other@example.test", code, now=NOW)[1]
        )

    def test_exhaustion(self) -> None:
        current: Challenge | None
        current, code = issue(KEY, "a", EMAIL, now=NOW)
        wrong = f"{(int(code) + 1) % 1000000:06d}"

        for _ in range(5):
            current, accepted = redeem(current, KEY, "a", EMAIL, wrong, now=NOW)
            self.assertFalse(accepted)
        self.assertIsNone(current)
        self.assertFalse(redeem(current, KEY, "a", EMAIL, code, now=NOW)[1])


def test_replacement_and_configurable_limits() -> None:
    from unittest.mock import patch

    with patch("app.p2_core.secrets.randbelow", side_effect=[1, 2]):
        _, old = issue(KEY, "a", EMAIL, now=NOW)
        new, fresh = issue(KEY, "a", EMAIL, now=NOW + 60, ttl=90, attempts=2)
    assert new.expires == NOW + 150
    remaining, accepted = redeem(new, KEY, "a", EMAIL, old, now=NOW + 61)
    assert not accepted and remaining is not None and remaining.attempts == 1
    assert redeem(remaining, KEY, "a", EMAIL, fresh, now=NOW + 62) == (None, True)


def test_modes_do_not_mix() -> None:
    import pytest

    from app.config import load_settings

    env = {
        "DATABASE_URL": "postgresql+psycopg://cu@postgres/cu",
        "POSTGRES_PASSWORD": "test",
        "REDIS_URL": "redis://redis/0",
    }
    for mode, token in (("true", TOKEN), ("false", "")):
        with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
            load_settings({**env, "DEMO_MODE": mode, "TELEGRAM_BOT_TOKEN": token})

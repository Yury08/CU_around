import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app import identity, main

API = "/api/v1"


@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="requires PostgreSQL and Redis"
)
def test_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    run = uuid4().hex
    original = identity.login

    def capture(email: str, code: str) -> None:
        outbox[email] = code

    async def isolated(req: Request, subject: str) -> dict[str, str]:
        return await original(req, run + subject)

    outbox: dict[str, str] = {}
    monkeypatch.setattr(identity, "deliver", capture)
    monkeypatch.setattr(identity, "login", isolated)
    monkeypatch.setenv("EMAIL_DOMAIN", "example.test")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with TestClient(main.app) as client:

        def login(alias: str) -> dict[str, str]:
            result = client.post(API + "/auth/demo", json={"alias": alias})
            assert result.status_code == 200
            return {"Authorization": "Bearer " + result.json()["token"]}

        def confirm(headers: dict[str, str], alias: str) -> None:
            email = run + alias + "@example.test"
            payload = {"email": email}
            assert (
                client.post(
                    API + "/auth/email", headers=headers, json=payload
                ).status_code
                == 204
            )
            assert (
                client.post(
                    API + "/auth/email", headers=headers, json=payload
                ).status_code
                == 429
            )
            payload["code"] = outbox[email]

            def attempt() -> int:
                return client.post(
                    API + "/auth/verify", headers=headers, json=payload
                ).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks = [pool.submit(attempt) for _ in range(2)]
                assert sum(f.result() == 204 for f in tasks) == 1
            assert attempt() == 409

        assert client.get(API + "/me").status_code == 401
        assert (
            client.post(
                API + "/auth/demo", json={"alias": "student", "id": 1}
            ).status_code
            == 422
        )
        a, b = login("student"), login("captain")
        me = API + "/me"
        detail = API + "/profiles/" + client.get(me, headers=a).json()["id"]
        assert client.get(detail, headers=b).status_code == 403
        assert (
            client.post(
                API + "/auth/email", headers=a, json={"email": "a@sub.example.test"}
            ).status_code
            == 422
        )
        confirm(a, "a")
        confirm(b, "b")
        data = {"degree": "master", "course": 3, "name": "Ира"}
        assert client.put(me, headers=a, json=data).status_code == 422
        data["course"] = 2
        for mode, expected in [("event", 404), ("students", 200), ("hidden", 404)]:
            data["visibility"] = mode
            assert client.put(me, headers=a, json=data).status_code == 204
            result = client.get(detail, headers=b)
            assert result.status_code == expected
            assert result.headers["cache-control"] == "no-store"
            assert "email" not in result.json()
        second = login("student")
        assert client.post(API + "/auth/logout", headers=a).status_code == 204
        assert client.get(me, headers=a).status_code == 401
        assert client.delete(me, headers=second).status_code == 204
        assert client.get(me, headers=second).status_code == 401
        assert client.delete(me, headers=b).status_code == 204

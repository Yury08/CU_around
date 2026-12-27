import os
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app import identity, main

API = "/api/v1"
EVENTS = API + "/events"


@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="requires PostgreSQL and Redis"
)
def test_publish_open_archive(monkeypatch: pytest.MonkeyPatch) -> None:
    run = uuid4().hex
    original = identity.login
    outbox: dict[str, str] = {}

    async def isolated(req: Request, subject: str) -> dict[str, str]:
        return await original(req, run + subject)

    def capture(email: str, code: str) -> None:
        outbox[email] = code

    monkeypatch.setattr(identity, "login", isolated)
    monkeypatch.setattr(identity, "DEMO_ADMIN_SUBJECT", run + "demo:admin")
    monkeypatch.setattr(identity, "deliver", capture)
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
            assert (
                client.post(
                    API + "/auth/email", headers=headers, json={"email": email}
                ).status_code
                == 204
            )
            assert (
                client.post(
                    API + "/auth/verify",
                    headers=headers,
                    json={"email": email, "code": outbox[email]},
                ).status_code
                == 204
            )

        admin = login("admin")
        student = login("student")
        event = {
            "title": "Буткемп " + run,
            "theme": "Анализ данных",
            "description": "Два дня",
        }
        assert client.post(EVENTS, headers=admin, json=event).status_code == 403
        confirm(admin, "a")
        assert client.get(API + "/me", headers=admin).json()["can_publish_events"]
        for extra in (
            {"min_size": 6},
            {"demo": False},
            {"recruitment_deadline": "2027-01-05T12:00"},
        ):
            assert (
                client.post(EVENTS, headers=admin, json={**event, **extra}).status_code
                == 422
            )
        result = client.post(EVENTS, headers=admin, json=event)
        assert result.status_code == 201
        card = result.json()
        assert (card["min_size"], card["max_size"]) == (4, 5)
        url = EVENTS + "/" + card["id"]
        assert client.get(url).status_code == 401
        assert client.get(url, headers=student).status_code == 403
        assert client.get(EVENTS, headers=student).status_code == 403
        confirm(student, "b")
        search = EVENTS + "?q=" + run.upper()
        assert client.get(search, headers=student).json() == {
            "items": [card],
            "total": 1,
        }
        assert client.get(search + "&offset=1", headers=student).json() == {
            "items": [],
            "total": 1,
        }
        assert client.get(search + "&limit=51", headers=student).status_code == 422
        assert not client.get(API + "/me", headers=student).json()["can_publish_events"]
        assert client.post(EVENTS, headers=student, json=event).status_code == 403
        assert client.get(url, headers=student).json() == card
        assert client.post(url + "/archive", headers=student).status_code == 403
        assert client.post(url + "/archive", headers=admin).status_code == 204
        assert client.get(search, headers=student).json() == {"items": [], "total": 0}
        archived = client.get(url, headers=student)
        assert archived.status_code == 404
        assert (
            archived.json()
            == client.get(EVENTS + "/" + str(uuid4()), headers=student).json()
        )
        for headers in [admin, student]:
            assert client.delete(API + "/me", headers=headers).status_code == 204

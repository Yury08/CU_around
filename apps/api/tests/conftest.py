"""Isolated demo accounts shared by event and team scenarios."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app import identity, main

EVENT = {"title": "Буткемп", "theme": "Данные", "description": "Практикум"}
PROFILE = {"name": "Ира", "course": 2, "degree": "master", "bio": "Обо мне"}
FORM = {
    "role": "Backend",
    "additional_roles": ["QA"],
    "skills": ["Python", "SQL"],
    "hours": 10,
    "goal": "Опыт",
    "description": "Проект для буткемпа",
    "portfolio": "https://example.test/work",
    "status": "active",
}
EMPTY = {"items": [], "total": 0}


@dataclass(repr=False)
class User:
    client: TestClient
    headers: dict[str, str]

    def request(
        self, method: str, path: str, body: object = None, expected: int = 200
    ) -> Any:
        response = self.client.request(
            method, "/api/v1" + path, headers=self.headers, json=body
        )
        assert response.status_code == expected, (method, path, response.status_code)
        assert response.headers["cache-control"] == "no-store"
        return response.json() if response.content else None

    deleted: bool = False

    def delete(self) -> None:
        self.request("DELETE", "/me", expected=204)
        self.deleted = True

    def get(self, path: str, expected: int = 200) -> Any:
        return self.request("GET", path, expected=expected)

    def put(self, path: str, body: object, expected: int = 200) -> Any:
        return self.request("PUT", path, body, expected)


Users = tuple[User, User, User]


@pytest.fixture
def users(monkeypatch: pytest.MonkeyPatch) -> Iterator[Users]:
    prefix = uuid4().hex
    original = identity.login
    outbox: dict[str, str] = {}

    async def isolated(req: Request, subject: str) -> dict[str, str]:
        return await original(req, prefix + subject)

    monkeypatch.setattr(identity, "login", isolated)
    monkeypatch.setattr(identity, "DEMO_ADMIN_SUBJECT", prefix + "demo:admin")
    monkeypatch.setattr(identity, "deliver", outbox.__setitem__)
    monkeypatch.setenv("EMAIL_DOMAIN", "example.test")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)

    with TestClient(main.app) as client:

        def login(alias: str) -> User:
            result = client.post("/api/v1/auth/demo", json={"alias": alias})
            assert result.status_code == 200
            user = User(client, {"Authorization": "Bearer " + result.json()["token"]})
            if alias == "student":
                private = "/events/" + str(uuid4())
                for suffix in (
                    "/teams",
                    "/participants",
                    "/me",
                    "/participants/" + str(uuid4()),
                ):
                    user.get(private + suffix, 403)
                user.put(private + "/me", FORM, 403)
            email = prefix + alias + "@example.test"
            user.request("POST", "/auth/email", {"email": email}, 204)
            user.request(
                "POST", "/auth/verify", {"email": email, "code": outbox.pop(email)}, 204
            )
            return user

        accounts = login("admin"), login("student"), login("captain")
        try:
            yield accounts
        finally:
            for user in accounts:
                if not user.deleted:
                    user.delete()


@pytest.fixture
def event(users: Users) -> Iterator[str]:
    admin, _, _ = users
    card = admin.request("POST", "/events", EVENT, 201)
    path = "/events/" + card["id"]
    try:
        yield path
    finally:
        admin.request("POST", path + "/archive", expected=204)

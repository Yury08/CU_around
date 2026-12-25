"""Cross-account checks through the public HTTP contract, with local mail capture."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app import identity, main

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="requires PostgreSQL and Redis"
)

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
                user.request("DELETE", "/me", expected=204)


@pytest.fixture
def event(users: Users) -> Iterator[str]:
    admin, _, _ = users
    card = admin.request("POST", "/events", EVENT, 201)
    path = "/events/" + card["id"]
    try:
        yield path
    finally:
        admin.request("POST", path + "/archive", expected=204)


def test_draft_to_archive(users: Users) -> None:
    admin, student, _ = users
    key = uuid4().hex
    now = datetime.now(UTC).replace(microsecond=0)
    dates = {
        "checked_at": now.isoformat(),
        "recruitment_deadline": (now + timedelta(days=2)).isoformat(),
        "registration_deadline": (now + timedelta(days=3)).isoformat(),
        "starts_at": (now + timedelta(days=4)).isoformat(),
        "ends_at": (now + timedelta(days=5)).isoformat(),
    }
    details = {
        **EVENT,
        "organizer": "Клуб " + key,
        "category": "Буткемп",
        "format": "Очно",
        "min_size": 2,
        "max_size": 4,
        "restrictions": "Только студенты",
        "origin": "manual",
        "external_id": key,
        "source_url": "https://example.test/source",
        "registration_url": "https://example.test/signup",
        "participation": "team",
        "required_roles": ["QA"],
        "recommended_roles": ["Backend"],
        "mixed_courses": False,
        "single_team": False,
    }
    draft = {**details, **dates, "status": "draft"}
    result = admin.request("POST", "/events", draft, 201)
    path = "/events/" + result["id"]
    search = "/events?q=" + key
    assert student.get(search) == EMPTY
    student.get(path, 404)
    student.get(search + "&drafts=true", 403)
    assert admin.get(search + "&drafts=true")["total"] == 1
    assert admin.get(path)["status"] == "draft"
    published = {**draft, "status": "published", "title": "Обновлённый буткемп"}
    student.put(path, published, 403)
    for extra in (
        {"source_url": "javascript:alert(1)"},
        {"registration_url": "http://example.test/"},
        {"starts_at": dates["ends_at"], "ends_at": dates["starts_at"]},
        {"checked_at": "2030-01-01T10:00"},
        {"status": "archived"},
        {"max_size": 1},
    ):
        admin.put(path, {**published, **extra}, 422)
    assert admin.get(path)["status"] == "draft"
    admin.put(path, published)
    card = student.get(path)
    assert card["title"] == published["title"]
    assert card["status"] == "published" and card["recruitment_open"]
    for field in details.keys() - {"title"}:
        assert card[field] == details[field]
    for field, stamp in dates.items():
        assert datetime.fromisoformat(card[field]) == datetime.fromisoformat(stamp)
    assert student.get(search) == {"items": [card], "total": 1}
    admin.put(path, draft, 409)
    student.request("POST", path + "/cancel", expected=403)
    admin.request("POST", path + "/cancel", expected=204)
    cancelled = student.get(path)
    assert cancelled["status"] == "cancelled" and not cancelled["recruitment_open"]
    admin.put(path, published, 409)
    admin.request("POST", path + "/archive", expected=204)
    assert student.get(search) == EMPTY
    for suffix in ("", "/teams", "/participants", "/me"):
        student.get(path + suffix, 404)


def test_profile_scope_filters_and_visibility(users: Users, event: str) -> None:
    admin, owner, viewer = users
    owner.put("/me", PROFILE, 204)
    uid = owner.get("/me")["id"]
    mine = event + "/me"
    people = event + "/participants"
    direct = people + "/" + uid
    assert owner.get(mine) is None
    owner.put(mine, {**FORM, "status": "draft"})
    assert viewer.get(people) == EMPTY
    assert viewer.get(mine) is None
    viewer.get(direct, 404)
    owner.put(mine, {**FORM, "status": "paused"}, 409)
    assert owner.put(mine, FORM) == FORM
    assert owner.get(mine) == FORM
    assert owner.get(event)["my_status"] == "active"
    assert viewer.get(event)["my_status"] is None
    assert viewer.get(event)["participant_count"] == 1
    viewer.get("/profiles/" + uid, 404)
    person = viewer.get(direct)
    assert person["id"] == uid and person["name"] == PROFILE["name"]
    assert person["description"] == FORM["description"]
    assert not (
        {"email", "subject", "bio", "visibility", "token", "telegram_id"}
        & person.keys()
    )
    listed = viewer.get(people)["items"][0]
    assert listed["id"] == uid and set(listed) == set(person)
    assert viewer.get(people + "?limit=1")["total"] == 1
    filters = "role=QA&skill=Python&skill=SQL&goal=Опыт&hours=10&degree=master&course=2"
    assert viewer.get(people + "?" + filters)["total"] == 1
    assert viewer.get(people + "?role=Backend")["total"] == 1
    assert viewer.get(people + "?q=Ира")["total"] == 1
    assert viewer.get(people + "?offset=1") == {"items": [], "total": 1}
    for mismatch in (
        "role=Design",
        "skill=Go",
        "hours=11",
        "goal=Приз",
        "degree=bachelor",
        "course=1",
    ):
        assert viewer.get(people + "?" + mismatch) == EMPTY
    owner.put(mine, {**FORM, "description": "Обновлено"})
    assert viewer.get(direct)["description"] == "Обновлено"
    assert owner.get("/me")["profile"]["bio"] == PROFILE["bio"]

    owner.put("/me", {**PROFILE, "visibility": "hidden"}, 204)
    assert owner.get(mine)["status"] == "paused"
    owner.put(mine, FORM, 409)
    for user in (viewer, admin):
        assert user.get(event)["participant_count"] == 0
        assert user.get(people + "?q=Ира") == EMPTY
        assert user.get(direct, 404) == user.get(people + "/" + str(uuid4()), 404)
        user.get("/profiles/" + uid, 404)
    owner.put("/me", {**PROFILE, "visibility": "students"}, 204)
    assert viewer.get(people) == EMPTY
    viewer.get("/profiles/" + uid)
    for status, total in (
        ("active", 1),
        ("paused", 0),
        ("active", 1),
        ("closed", 0),
        ("draft", 0),
    ):
        owner.put(mine, {**FORM, "status": status})
        assert viewer.get(people)["total"] == total
        assert viewer.get(event)["participant_count"] == total


def test_recruitment_deadline_and_event_isolation(users: Users, event: str) -> None:
    admin, owner, viewer = users
    owner.put("/me", PROFILE, 204)
    uid = owner.get("/me")["id"]
    owner.put(event + "/me", FORM)
    other = "/events/" + admin.request("POST", "/events", EVENT, 201)["id"]
    try:
        viewer.get(other + "/participants/" + uid, 404)
        assert owner.get(other + "/me") is None
        owner.put(other + "/me", {**FORM, "role": "Design"})
        past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        admin.put(event, {**EVENT, "recruitment_deadline": past})
        assert not viewer.get(event)["recruitment_open"]
        assert viewer.get(event)["participant_count"] == 0
        assert viewer.get(event + "/participants") == EMPTY
        viewer.get(event + "/participants/" + uid, 404)
        owner.put(event + "/me", FORM, 409)
        owner.put(event + "/me", {**FORM, "status": "closed"})
        assert viewer.get(other + "/participants/" + uid)["role"] == "Design"
        admin.request("POST", other + "/cancel", expected=204)
        assert viewer.get(other)["participant_count"] == 0
        viewer.get(other + "/participants/" + uid, 404)
        owner.put(other + "/me", FORM, 409)
    finally:
        admin.request("POST", other + "/archive", expected=204)


def test_untrusted_fields_and_concurrent_publication(users: Users, event: str) -> None:
    _, owner, viewer = users
    mine = event + "/me"
    owner.put("/me", PROFILE, 204)
    for extra in (
        {"user_id": viewer.get("/me")["id"]},
        {"status": "accepted"},
        {"hours": 169},
        {"portfolio": "javascript:alert(1)"},
        {"portfolio": "https://t.me/example"},
        {"description": "Для связи @example"},
        {"additional_roles": ["QA", "qa"]},
        {"skills": ["x" * 49]},
        {"description": "a" * 801},
    ):
        owner.put(mine, {**FORM, **extra}, 422)
    assert owner.get(mine) is None
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = [pool.submit(owner.put, mine, FORM) for _ in range(2)]
        for write in writes:
            assert write.result() == FORM
    assert viewer.get(event + "/participants")["total"] == 1
    assert viewer.get(event)["participant_count"] == 1


def test_individual_event_has_no_recruitment(users: Users, event: str) -> None:
    admin, owner, viewer = users
    owner.put("/me", PROFILE, 204)
    individual = {**EVENT, "participation": "individual", "min_size": 1, "max_size": 1}
    admin.put(event, {**individual, "required_roles": ["Backend"]}, 422)
    admin.put(event, individual)
    card = viewer.get(event)
    assert not card["recruitment_open"]
    assert card["team_count"] == card["participant_count"] == 0
    owner.put(event + "/me", FORM, 409)


def test_demo_filters_and_matching(users: Users) -> None:
    from uuid import uuid5

    from app.seed import seed

    admin, student, _ = users
    namespace = uuid4()

    async def examples() -> str:
        async with main.app.state.db.begin() as conn:
            uid = await seed(conn, namespace)
            assert await seed(conn, namespace) == uid
        return "/events/" + str(uid)

    assert student.client.portal
    path = student.client.portal.call(examples)
    try:
        student.get("/events/" + str(uuid5(namespace, "archive")), 404)
        card = student.get(path)
        assert card["team_count"] == 1 and card["participant_count"] == 3
        teams = path + "/teams"
        result = student.get(teams + "?role=backend&skill=SQL&degree=master&course=1")
        assert result["total"] == 1
        team = result["items"][0]
        assert (team["filled"], team["capacity"]) == (3, 5)
        assert len(team["roles"]) == 2 and len(team["reasons"]) == 2
        assert not ({"cohorts", "chat", "email", "demo"} & team.keys())
        for wrong in ("role=QA", "skill=Rust", "hours=11", "degree=master&course=3"):
            assert student.get(teams + "?" + wrong) == EMPTY
        student.put("/me", PROFILE, 204)
        student.put(path + "/me", FORM)
        assert len(student.get(teams)["items"][0]["reasons"]) == 3
        assert student.get(path + "/participants?skill=Figma")["total"] == 1
    finally:
        for key in ("bootcamp", "case"):
            admin.request(
                "POST",
                "/events/" + str(uuid5(namespace, key)) + "/archive",
                expected=204,
            )


def test_expired_search_stays_private_after_extension(users: Users, event: str) -> None:
    from sqlalchemy import text

    admin, owner, viewer = users
    owner.put("/me", PROFILE, 204)
    owner.put(event + "/me", FORM)

    async def expire() -> None:
        async with main.app.state.db.begin() as conn:
            await conn.execute(
                text("""UPDATE events SET recruitment_deadline=now()-interval '1 second'
                WHERE id=CAST(:id AS uuid)"""),
                {"id": event.rsplit("/", 1)[1]},
            )

    assert owner.client.portal
    owner.client.portal.call(expire)
    assert viewer.get(event + "/participants") == EMPTY
    assert owner.get(event + "/me")["status"] == "closed"
    admin.put(event, EVENT)
    assert viewer.get(event + "/participants") == EMPTY
    assert owner.get(event)["my_status"] == "closed"

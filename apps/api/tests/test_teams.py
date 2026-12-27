"""Cross-account P4 checks against real PostgreSQL transactions."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from conftest import EMPTY, EVENT, FORM, PROFILE, User, Users

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1", reason="requires PostgreSQL and Redis"
)

TEAM = {
    "name": "Карта",
    "idea": "Поиск маршрута",
    "goal": "Практика",
    "captain_role": "Аналитик",
    "roles": ["Backend", "Backend", "QA"],
    "chat_url": "https://t.me/+PrivateGroup",
    "skills": ["Python"],
}
SMALL = {**EVENT, "min_size": 2, "max_size": 2}


@pytest.fixture
def people(users: Users) -> Users:
    for course, user in enumerate(users, 1):
        user.put(
            "/me",
            {
                **PROFILE,
                "name": f"Студент {course}",
                "degree": "bachelor",
                "course": course,
            },
            204,
        )
    return users


def create(user: User, event: str, **fields: Any) -> str:
    row = user.request("POST", event + "/teams", {**TEAM, **fields}, 201)
    assert row["is_captain"] and row["filled"] == 1
    assert row["members"][0]["captain"]
    return "/teams/" + str(row["id"])


def apply(user: User, team: str, **fields: str) -> str:
    row = user.request("POST", team + "/requests", {"role": "Backend", **fields}, 201)
    assert not row["incoming"] and row["status"] == "pending"
    return "/requests/" + str(row["id"])


def act(user: User, path: str, body: object = None, status: int = 204) -> None:
    user.request("POST", path, body, status)


def race(*actions: tuple[User, str]) -> list[int]:
    start = Barrier(len(actions))

    def accept(action: tuple[User, str]) -> int:
        user, path = action
        start.wait(timeout=5)
        return user.client.post(
            "/api/v1" + path + "/accept", headers=user.headers
        ).status_code

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return sorted(pool.map(accept, actions))


def test_last_place(people: Users, event: str) -> None:
    admin, student, captain = people
    admin.put(event, SMALL)
    team = create(captain, event, roles=["Backend"])
    one, two = apply(student, team), apply(admin, team)
    assert race((captain, one), (captain, two)) == [204, 409]
    row = captain.get(team)
    assert row["filled"] == len(row["members"]) == 2 and not row["roles"]
    assert admin.get(event + "/teams") == EMPTY
    assert sorted(x["status"] for x in captain.get("/me/requests")["items"]) == [
        "accepted",
        "expired",
    ]
    assert sum(u.get("/me/teams")["total"] for u in (admin, student)) == 1


def test_two_captains(people: Users, event: str) -> None:
    admin, student, captain = people
    student.put(event + "/me", FORM)
    other = "/events/" + admin.request("POST", "/events", EVENT, 201)["id"]
    try:
        student.put(other + "/me", FORM)
        a, b = create(admin, event), create(captain, event)
        assert race((admin, apply(student, a)), (captain, apply(student, b))) == [
            204,
            409,
        ]
        assert sorted([admin.get(a)["filled"], captain.get(b)["filled"]]) == [1, 2]
        assert student.get("/me/teams")["total"] == 1
        assert student.get(event + "/me")["status"] == "closed"
        student.put(event + "/me", FORM, 409)
        assert student.get(other + "/me") == FORM
        create(student, other)
        assert student.get("/me/teams")["total"] == 2
    finally:
        act(admin, other + "/archive")


def test_contacts_registration_and_transfer(people: Users, event: str) -> None:
    admin, student, captain = people
    admin.put(event, {**EVENT, "min_size": 2, "required_roles": ["Backend"]})
    team = create(captain, event)
    uid = student.get("/me")["id"]
    assert student.get("/me/contact") == {"username": None, "share": True}
    contact = {"username": "fictional_user", "share": True}
    student.put("/me/contact", contact)
    public = student.get(team)
    assert public["chat_url"] is None and not public["members"]
    assert not captain.get(team)["ready"]
    act(captain, team + "/register", status=409)
    student.put(team, TEAM, 403)
    act(student, team + "/transfer", {"user_id": uid}, 403)
    req = apply(student, team, comment="Пишу на Python")
    assert admin.get("/me/requests") == EMPTY
    assert "fictional_user" not in str(captain.get("/me/requests"))
    act(student, req + "/accept", status=403)
    act(admin, req + "/reject", status=403)
    assert race((captain, req), (captain, req)) == [204, 204]
    act(captain, req + "/reject", status=409)
    row = captain.get(team)
    assert row["ready"] and not row["registered"] and not row["needs_review"]
    assert sorted(row["roles"]) == ["Backend", "QA"]
    assert student.get(team)["chat_url"] == TEAM["chat_url"]
    assert "fictional_user" in str(row["members"])
    assert "fictional_user" not in str(admin.get(team))
    student.put("/me/contact", {**contact, "share": False})
    assert "fictional_user" not in str(captain.get(team))
    act(student, team + "/register", status=403)
    act(captain, team + "/register")
    assert student.get(team)["registered"]
    act(captain, team + "/leave", status=409)
    act(captain, team + "/transfer", {"user_id": uid})
    assert student.get(team)["is_captain"]
    act(captain, team + "/leave")
    assert student.get(team)["needs_review"]
    assert captain.get(team)["chat_url"] is None
    assert not student.get(team)["ready"]
    act(student, team + "/disband", {"confirm": False}, 422)
    act(student, team + "/disband", {"confirm": True})
    assert student.get("/me/teams")["items"][0]["archived"]
    admin.get(team, 404)


def test_invitation_and_reversal(people: Users, event: str) -> None:
    admin, student, captain = people
    team = create(captain, event)
    uid = student.get("/me")["id"]
    student.put(event + "/me", FORM)
    req = apply(captain, team, candidate_id=uid)
    reverse = student.request("POST", team + "/requests", {"role": "QA"})
    assert reverse["incoming"] and req.endswith(reverse["id"])
    assert reverse["direction"] == "invitation"
    act(captain, req + "/accept", status=403)
    act(student, req + "/reject")
    act(student, req + "/accept", status=409)
    req = apply(captain, team, candidate_id=uid)
    act(captain, req + "/withdraw")
    req = apply(student, team)
    act(student, req + "/withdraw")
    req = apply(student, team)
    act(captain, req + "/reject")
    req = apply(captain, team, candidate_id=uid)
    act(student, req + "/accept")
    assert student.get(team)["is_member"]
    captain.put(team, {**TEAM, "roles": ["QA"], "recruiting": False})
    act(captain, team + "/remove", {"user_id": uid})
    assert admin.get(event + "/teams") == EMPTY
    assert not captain.get(team)["recruiting"]
    assert sorted(captain.get(team)["roles"]) == ["Backend", "QA"]
    assert student.get("/me/teams") == EMPTY
    assert student.get("/me/requests?limit=1&offset=2")["total"] == 5


def test_rules_rechecked(people: Users, event: str) -> None:
    admin, student, captain = people
    team = create(captain, event)
    req = apply(student, team)
    admin.put(event, {**EVENT, "mixed_courses": False})
    act(captain, req + "/accept", status=409)
    assert captain.get(team)["filled"] == 1
    admin.put(event, EVENT)
    captain.put(team, {**TEAM, "recruiting": False})
    act(captain, req + "/accept", status=409)
    assert student.get(event)["team_count"] == 0
    captain.put(team, TEAM)
    admin.put(event, {**EVENT, "recruitment_deadline": "2020-01-01T00:00:00Z"})
    act(captain, req + "/accept", status=409)
    act(student, team + "/requests", {"role": "Backend"}, 409)
    assert captain.get(team)["filled"] == 1
    assert student.get("/me/requests")["items"][0]["status"] == "expired"
    admin.put(event, EVENT)
    act(captain, req + "/accept", status=409)
    req = apply(student, team)
    act(admin, event + "/cancel")
    act(captain, req + "/accept", status=409)
    assert not captain.get(team)["recruitment_open"]


def test_multiple_teams_and_required_roles(people: Users, event: str) -> None:
    admin, student, captain = people
    rules = {**EVENT, "min_size": 2, "single_team": False, "required_roles": ["QA"]}
    admin.put(event, rules)
    a, b = create(admin, event), create(captain, event)
    one, two = apply(student, a), apply(student, b, role="QA")
    assert race((admin, one), (captain, two)) == [204, 204]
    assert student.get("/me/teams?limit=1")["total"] == 2
    assert not admin.get(a)["ready"] and captain.get(b)["ready"]
    act(admin, a + "/register", status=409)
    admin.put(event, EVENT, 409)
    admin.put(event, {**rules, "max_size": 2}, 409)
    admin.put(event, {**rules, "registration_deadline": "2020-01-01T00:00:00Z"})
    act(captain, b + "/register", status=409)


def test_invalid_payloads_and_hidden_invitee(people: Users, event: str) -> None:
    _, student, captain = people
    for extra in (
        {"goal": " "},
        {"chat_url": "https://t.me.evil.test/chat"},
        {"skills": ["@handle"]},
        {"roles": [""]},
        {"is_captain": True},
    ):
        act(captain, event + "/teams", {**TEAM, **extra}, 422)
    team = create(captain, event)
    student.put(event + "/me", FORM)
    student.put("/me", {**PROFILE, "visibility": "hidden"}, 204)
    uid = student.get("/me")["id"]
    act(captain, team + "/requests", {"candidate_id": uid, "role": "QA"}, 404)
    act(student, team + "/requests", {"role": "Backend", "comment": "@handle"}, 422)
    student.put("/me/contact", {"username": "https://evil.test", "share": True}, 422)
    assert student.get("/me/requests") == EMPTY


def test_database_constraints(people: Users, event: str) -> None:
    """Bypass the HTTP checks to exercise both DB guards directly."""
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from app import main

    admin, student, captain = people
    admin.put(event, SMALL)
    full = create(captain, event, roles=["Backend"])
    other = create(admin, event, roles=[])
    act(captain, apply(student, full) + "/accept")

    async def insert(team: str, user_id: str) -> str:
        with pytest.raises(IntegrityError) as error:
            async with main.app.state.db.begin() as conn:
                await conn.execute(
                    text("""INSERT INTO team_memberships
                    (team_id,event_id,account_id,role,exclusive)
                    VALUES (:team,:event,:uid,'QA',false)"""),
                    {
                        "team": team.split("/")[-1],
                        "event": event.split("/")[-1],
                        "uid": user_id,
                    },
                )
        return str(getattr(error.value.orig, "sqlstate", None))

    portal = admin.client.portal
    assert portal
    assert portal.call(insert, full, admin.get("/me")["id"]) == "23514"
    assert portal.call(insert, other, student.get("/me")["id"]) == "23505"


def test_delete_captain(people: Users, event: str) -> None:
    admin, student, captain = people
    team = create(captain, event)
    act(captain, apply(student, team) + "/accept")
    req = apply(admin, team)
    captain.delete()
    captain.get(team, 401)
    assert student.get(team)["is_captain"]
    assert student.get(team)["filled"] == 1
    act(student, req + "/reject")
    student.delete()
    admin.get(team, 404)
    assert admin.get(event)["team_count"] == 0

"""Member-only details and captain operations."""

from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from app import team_store as store
from app.discovery import Page, Public
from app.event_fields import Link, Tag, Tags
from app.events import Limit, Offset
from app.identity import Input, PrivateRoute, Student, fail, settings

router = APIRouter(prefix="/api/v1", route_class=PrivateRoute)


class Contact(Input):
    username: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
    share: StrictBool = True


@router.get("/me/contact")
async def contact(req: Request, me: Student) -> Contact:
    async with req.app.state.db.connect() as conn:
        row = (
            (
                await conn.execute(
                    text("SELECT username,share FROM accounts WHERE id=:uid"),
                    {"uid": me.id},
                )
            )
            .mappings()
            .one()
        )
        return Contact(**row)


@router.put("/me/contact")
async def save_contact(req: Request, me: Student, body: Contact) -> Contact:
    async with req.app.state.db.begin() as conn:
        await conn.execute(
            text("UPDATE accounts SET username=:username,share=:share WHERE id=:uid"),
            {**body.model_dump(), "uid": me.id},
        )
    return body


class TeamInput(Input):
    name: Public = Field(min_length=1, max_length=80)
    idea: Public = Field(min_length=1, max_length=500)
    goal: Public = Field(min_length=1, max_length=120)
    captain_role: Tag
    roles: list[Tag] = Field(default_factory=list)
    skills: Tags = Field(default_factory=list)
    hours: int | None = Field(default=None, ge=1, le=168, strict=True)
    description: Public = Field(default="", max_length=1000)
    logo_url: Link | None = None
    chat_url: str | None = Field(
        default=None,
        max_length=500,
        pattern=r"^https://t\.me/(?:\+|joinchat/)?[a-zA-Z0-9_-]+$",
    )
    recruiting: StrictBool = True


class Member(BaseModel):
    id: UUID
    name: str
    degree: str
    course: int
    role: str
    captain: bool
    username: str | None


class TeamDetail(TeamInput):
    id: UUID
    filled: int
    capacity: int
    min_size: int
    deadline: datetime | None
    reasons: list[str] = Field(default_factory=list)
    event_id: UUID
    event_title: str
    registration_url: str | None
    registration_deadline: datetime | None
    is_captain: bool
    is_member: bool
    recruitment_open: bool
    archived: bool
    ready: bool
    registered: bool
    needs_review: bool
    issues: list[str]
    members: list[Member]


# A single statement reads permissions and sensitive fields at the same snapshot.
# No usernames, history, member IDs or chat link go to a nonmember.
_projection = """SELECT t.*, coalesce(mine.active,false) AS is_member,
    coalesce(mine.active AND mine.captain,false) AS is_captain,
    (t.event_open AND t.recruiting AND NOT t.archived AND t.filled<t.capacity
       AND cardinality(t.roles)>0) AS recruitment_open,
    coalesce((SELECT role FROM team_memberships WHERE team_id=t.id AND captain),'Капитан') AS captain_role,
    ARRAY(SELECT r FROM unnest(t.required_roles) r WHERE NOT EXISTS (
        SELECT FROM team_memberships WHERE team_id=t.id AND active AND lower(role)=lower(r))) AS missing,
    CASE WHEN mine.active THEN (SELECT json_agg(json_build_object(
        'id',a.id,'name',a.name,'degree',a.degree,'course',a.course,'role',m.role,
        'captain',m.captain,'username',CASE WHEN a.share THEN a.username END)
        ORDER BY m.captain DESC,m.joined_at,m.account_id)
        FROM team_memberships m JOIN accounts a ON m.account_id=a.id
        WHERE m.team_id=t.id AND m.active) ELSE '[]'::json END AS members
    FROM team_cards t LEFT JOIN team_memberships mine
        ON t.id=mine.team_id AND mine.account_id=:viewer
    WHERE t.demo=:demo"""


async def detail(
    conn: AsyncConnection, team: UUID, viewer: UUID, demo: bool
) -> TeamDetail:
    row = (
        (
            await conn.execute(
                text(
                    _projection
                    + """ AND t.id=:team AND
        (mine.account_id IS NOT NULL OR EXISTS (SELECT FROM visible_teams WHERE id=t.id))"""
                ),
                {"team": team, "viewer": viewer, "demo": demo},
            )
        )
        .mappings()
        .first()
    )
    if not row:
        fail(404, "not_found", "Команда недоступна.")
    return present(row)


def present(row: RowMapping) -> TeamDetail:
    issues = []
    if row["filled"] < row["min_size"]:
        issues.append(f"Не хватает участников · {row['min_size'] - row['filled']}")
    if row["missing"]:
        issues.append("Нужны роли · " + ", ".join(row["missing"]))
    fields = {k: row[k] for k in TeamDetail.model_fields if k in row}
    fields.update(
        archived=row["archived"] or row["event_archived"],
        ready=not issues and row["live"],
        issues=issues,
        chat_url=row["chat_url"] if row["is_member"] else None,
    )
    return TeamDetail(**fields)


@router.get("/teams/{team}")
async def team_detail(req: Request, me: Student, team: UUID) -> TeamDetail:
    async with req.app.state.db.connect() as conn:
        return await detail(conn, team, me.id, settings(req).demo)


@router.get("/me/teams")
async def my_teams(
    req: Request, me: Student, limit: Limit = 12, offset: Offset = 0
) -> Page[TeamDetail]:
    async with req.app.state.db.connect() as conn:
        params = {
            "viewer": me.id,
            "limit": limit,
            "offset": offset,
            "demo": settings(req).demo,
        }
        rows = (
            (
                await conn.execute(
                    text(
                        _projection
                        + """
            AND mine.account_id IS NOT NULL
            ORDER BY (t.archived OR t.event_archived),t.updated_at DESC,t.id LIMIT :limit OFFSET :offset"""
                    ),
                    params,
                )
            )
            .mappings()
            .all()
        )
        total = await conn.scalar(
            text("""SELECT count(*) FROM team_cards t
            JOIN team_memberships m ON t.id=m.team_id
            WHERE m.account_id=:viewer AND t.demo=:demo"""),
            params,
        )
        return Page(items=[present(row) for row in rows], total=total)


_columns = tuple(
    k for k in TeamInput.model_fields if k not in {"roles", "captain_role"}
)


async def positions(
    conn: AsyncConnection, team: UUID, roles: list[str], available: int
) -> None:
    if len(roles) > available:
        fail(409, "capacity", "Позиций больше, чем свободных мест.")
    await conn.execute(
        text("DELETE FROM team_positions WHERE team_id=:team"), {"team": team}
    )
    await conn.execute(
        text("""INSERT INTO team_positions(team_id,role)
        SELECT :team, unnest(CAST(:roles AS text[]))"""),
        {"team": team, "roles": roles},
    )
    await store.expire(conn, team)


@router.post("/events/{event_id}/teams", status_code=201)
async def create(
    req: Request, me: Student, event_id: UUID, body: TeamInput
) -> TeamDetail:
    demo = settings(req).demo
    event = event_id
    team = uuid4()
    async with req.app.state.db.begin() as conn:
        account = (await store.accounts(conn, me.id))[me.id]
        params = {"event": event, "demo": demo, "team": team, **body.model_dump()}
        await conn.execute(
            text("SELECT id FROM events WHERE id=:event AND demo=:demo FOR UPDATE"),
            params,
        )
        rules = (
            (
                await conn.execute(
                    text("""SELECT * FROM listed_events
            WHERE id=:event AND demo=:demo AND status<>'draft'"""),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if not rules:
            fail(404, "not_found", "Событие недоступно.")
        if not rules["recruitment_open"]:
            fail(409, "closed", "Набор закрыт.")
        await store.eligible(conn, rules, account, event)
        keys = ", ".join(_columns)
        values = ", ".join(":" + k for k in _columns)
        await conn.execute(
            text(
                f"INSERT INTO teams (id,event_id,{keys}) VALUES (:team,:event,{values})"
            ),
            params,
        )
        await store.join(conn, team, event, me.id, body.captain_role, creator=True)
        await positions(conn, team, body.roles, rules["max_size"] - 1)
        return await detail(conn, team, me.id, demo)


@router.put("/teams/{team}")
async def edit(req: Request, me: Student, team: UUID, body: TeamInput) -> TeamDetail:
    demo = settings(req).demo
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, demo, me.id)
        store.captain(card)
        if not card["event_open"]:
            fail(409, "closed", "Набор закрыт.")
        await positions(conn, team, body.roles, card["capacity"] - card["filled"])
        changes = ", ".join(k + "=:" + k for k in _columns)
        params = {"team": team, **body.model_dump()}
        await conn.execute(
            text(f"UPDATE teams SET {changes},updated_at=now() WHERE id=:team"), params
        )
        if await conn.scalar(
            text("""UPDATE team_memberships SET role=:captain_role
            WHERE team_id=:team AND captain AND role<>:captain_role RETURNING account_id"""),
            params,
        ):
            await store.changed(conn, team)
        return await detail(conn, team, me.id, demo)


class Target(Input):
    user_id: UUID


class Confirmation(Input):
    confirm: StrictBool


@router.post("/teams/{team}/leave", status_code=204)
async def leave(req: Request, me: Student, team: UUID) -> None:
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, settings(req).demo, me.id)
        if card["is_captain"] is None:
            fail(403, "member", "Вы не в команде.")
        await store.remove(conn, team, me.id)


@router.post("/teams/{team}/remove", status_code=204)
async def remove(req: Request, me: Student, team: UUID, body: Target) -> None:
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, settings(req).demo, me.id)
        store.captain(card)
        await store.remove(conn, team, body.user_id)


@router.post("/teams/{team}/transfer", status_code=204)
async def transfer(req: Request, me: Student, team: UUID, body: Target) -> None:
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, settings(req).demo, me.id)
        store.captain(card)
        if body.user_id == me.id:
            fail(409, "member", "Вы уже капитан.")
        await store.transfer(conn, team, body.user_id)


@router.post("/teams/{team}/disband", status_code=204)
async def disband(req: Request, me: Student, team: UUID, body: Confirmation) -> None:
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, settings(req).demo, me.id)
        store.captain(card)
        if not body.confirm:
            fail(422, "confirm", "Подтвердите роспуск.")
        await store.disband(conn, team)


@router.post("/teams/{team}/register", status_code=204)
async def register(req: Request, me: Student, team: UUID) -> None:
    async with req.app.state.db.begin() as conn:
        card = await store.lock(conn, team, settings(req).demo, me.id)
        store.captain(card)
        if not (await detail(conn, team, me.id, settings(req).demo)).ready:
            fail(409, "requirements", "Проверьте требования мероприятия.")
        if not await conn.scalar(
            text("""UPDATE teams SET registered=true,needs_review=false
            FROM events e WHERE teams.id=:team AND e.id=teams.event_id
            AND (e.registration_deadline IS NULL OR e.registration_deadline>statement_timestamp())
            RETURNING teams.id"""),
            {"team": team},
        ):
            fail(409, "deadline", "Срок регистрации истёк.")

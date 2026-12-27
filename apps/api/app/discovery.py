"""Event-specific profiles, visibility and search. No membership mutations."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import AfterValidator, BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import MatchWeights
from app.event_fields import Link, Tags, public_text
from app.events import SearchStatus
from app.identity import Input, PrivateRoute, Student, fail, settings

router = APIRouter(prefix="/api/v1/events/{event_id}", route_class=PrivateRoute)
Public = Annotated[str, AfterValidator(public_text)]
Degree = Literal["bachelor", "master"]


class SearchFields(Input):
    role: Public = Field(default="", max_length=48)
    additional_roles: Tags = Field(default_factory=list)
    skills: Tags = Field(default_factory=list)
    goal: Public = Field(default="", max_length=120)
    hours: int | None = Field(default=None, ge=1, le=168, strict=True)
    description: Public = Field(default="", max_length=800)
    portfolio: Link | None = None


class SearchProfile(SearchFields):
    status: SearchStatus

    @model_validator(mode="after")
    def validate_role(self) -> Self:
        if self.status == "active" and not self.role:
            raise ValueError("Укажите роль.")
        if self.role.casefold() in map(str.casefold, self.additional_roles):
            raise ValueError("Основная роль повторяется.")
        return self


class Participant(SearchFields):
    id: UUID
    name: str
    degree: Degree
    course: int
    reasons: list[str]


class Team(BaseModel):
    id: UUID
    name: str
    idea: str
    filled: int
    capacity: int
    roles: list[str]
    skills: list[str]
    goal: str
    hours: int | None
    deadline: datetime | None
    reasons: list[str]


class Page[T](BaseModel):
    items: list[T]
    total: int


async def accessible(
    conn: AsyncConnection, event_id: UUID, demo: bool, *, writing: bool = False
) -> bool:
    # Wait for administrative changes before rechecking the wall-clock deadline.
    params = {"id": event_id, "demo": demo}
    if writing:
        await conn.execute(
            text("SELECT id FROM events WHERE id=:id AND demo=:demo FOR SHARE"), params
        )
    opened = await conn.scalar(
        text("""SELECT recruitment_open FROM listed_events
        WHERE id=:id AND demo=:demo AND status<>'draft'"""),
        params,
    )
    if opened is None:
        fail(404, "not_found", "Событие недоступно.")
    return bool(opened)


_profile_columns = tuple(SearchProfile.model_fields)


@router.get("/me")
async def mine(req: Request, me: Student, event_id: UUID) -> SearchProfile | None:
    async with req.app.state.db.connect() as conn:
        opened = await accessible(conn, event_id, settings(req).demo)
        row = (
            (
                await conn.execute(
                    text(
                        "SELECT "
                        + ", ".join(_profile_columns)
                        + """
            FROM event_search_profiles WHERE event_id=:event AND account_id=:uid"""
                    ),
                    {"event": event_id, "uid": me.id},
                )
            )
            .mappings()
            .first()
        )
        if not row:
            return None
        profile = SearchProfile(**row)
        if not opened:
            profile.status = "closed"
        return profile


# Same-status replacements are idempotent. A closed search can be started afresh.
_allowed: dict[str | None, set[str]] = {
    None: {"draft", "active"},
    "draft": {"active", "closed"},
    "active": {"paused", "closed"},
    "paused": {"active", "closed"},
    "closed": {"draft", "active"},
}


@router.put("/me")
async def save(
    req: Request, me: Student, event_id: UUID, body: SearchProfile
) -> SearchProfile:
    demo = settings(req).demo
    params = {"event": event_id, "uid": me.id, "demo": demo, **body.model_dump()}
    async with req.app.state.db.begin() as conn:
        # The account lock serializes the first INSERT too, including concurrent hiding.
        account = (
            (
                await conn.execute(
                    text("""SELECT name,visibility FROM accounts
            WHERE id=:uid AND demo=:demo AND email IS NOT NULL FOR NO KEY UPDATE"""),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if not account:
            fail(401, "session", "Войдите заново.")
        opened = await accessible(conn, event_id, demo, writing=True)
        old = await conn.scalar(
            text("""SELECT status FROM event_search_profiles
            WHERE event_id=:event AND account_id=:uid"""),
            params,
        )
        if not opened and body.status != "closed":
            fail(409, "ended", "Набор завершён.")
        if old != body.status and body.status not in _allowed[old]:
            fail(409, "status", "Обновите анкету и проверьте её статус.")
        if body.status == "active":
            if await conn.scalar(
                text("""SELECT 1 FROM team_memberships m
                JOIN events e ON e.id=m.event_id WHERE m.event_id=:event AND m.account_id=:uid
                AND m.active AND e.single_team"""),
                params,
            ):
                fail(409, "member", "Вы уже в команде этого события.")
            if not account["name"] or account["visibility"] == "hidden":
                fail(
                    409,
                    "profile",
                    "Заполните профиль и разрешите видимость при поиске.",
                )
            try:
                public_text(account["name"])
            except ValueError:
                fail(409, "profile", "Уберите контакты из имени.")
        columns = ", ".join(_profile_columns)
        values = ", ".join(":" + k for k in _profile_columns)
        previous = ", ".join("event_search_profiles." + k for k in _profile_columns)
        incoming = ", ".join("excluded." + k for k in _profile_columns)
        updates = ", ".join(k + "=excluded." + k for k in _profile_columns)
        await conn.execute(
            text(f"""INSERT INTO event_search_profiles
            (event_id,account_id,{columns}) VALUES (:event,:uid,{values})
            ON CONFLICT(event_id,account_id) DO UPDATE SET {updates},updated_at=now()
            WHERE ({previous}) IS DISTINCT FROM ({incoming})"""),
            params,
        )
    return body


class Filters(BaseModel):
    limit: int = Field(default=12, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=2147483647)
    q: str = Field(default="", max_length=100)
    role: str = Field(default="", max_length=48)
    skill: list[Annotated[str, Field(min_length=1, max_length=48)]] = Field(
        default_factory=list, max_length=12
    )
    goal: str = Field(default="", max_length=120)
    hours: int | None = Field(default=None, ge=1, le=168)
    course: int | None = Field(default=None, ge=1, le=3)
    degree: Degree | None = None


# These two fixed projections are the only sources for public search and counts.
_PEOPLE = """SELECT *, array_prepend(role,additional_roles) AS roles
    FROM visible_participants WHERE event_id=:event AND demo=:demo
    AND (:degree='' OR degree=:degree) AND (:course=0 OR course=:course)"""
_TEAMS = """SELECT * FROM visible_teams WHERE event_id=:event AND demo=:demo
    AND ((:degree='' AND :course=0) OR EXISTS (SELECT 1 FROM unnest(cohorts) AS c
        WHERE (:degree='' OR split_part(c,':',1)=:degree)
        AND (:course=0 OR split_part(c,':',2)=CAST(:course AS text))))"""


async def find[T: BaseModel](
    req: Request,
    me: Student,
    event_id: UUID,
    filters: Filters,
    model: type[T],
    uid: UUID | None = None,
) -> Page[T]:
    team = model is Team
    source = _TEAMS if team else _PEOPLE
    description = "idea" if team else "description"
    weights = MatchWeights()
    demo = settings(req).demo
    async with req.app.state.db.connect() as conn:
        await accessible(conn, event_id, demo)
        # Only the viewer's own active profile supplies optional preferences.
        own = (
            (
                await conn.execute(
                    text("""SELECT role,additional_roles,skills,goal,hours
            FROM visible_participants WHERE event_id=:event AND id=:viewer AND demo=:demo"""),
                    {"event": event_id, "viewer": me.id, "demo": demo},
                )
            )
            .mappings()
            .first()
        )
        roles = [own["role"], *own["additional_roles"]] if own else []
        params = {
            **filters.model_dump(),
            "event": event_id,
            "demo": demo,
            "course": filters.course or 0,
            "degree": filters.degree or "",
            "hours": filters.hours or 0,
            "uid": uid,
            "roles_pref": [filters.role] if filters.role else roles,
            "skills_pref": filters.skill or (own["skills"] if own else []),
            "goal_pref": filters.goal or (own["goal"] if own else ""),
            "hours_pref": filters.hours or ((own["hours"] or 0) if own else 0),
            "wr": weights.role,
            "ws": weights.skill,
            "wg": weights.goal,
            "wh": weights.hours,
        }
        filtered = f"""WITH candidates AS ({source}), filtered AS (
            SELECT * FROM candidates
            WHERE (CAST(:uid AS uuid) IS NULL OR id=:uid)
              AND strpos(lower(concat_ws(' ',name,{description},goal,array_to_string(roles,' '),
                    array_to_string(skills,' '))),lower(:q))>0
              AND (:role='' OR lower(:role) IN (SELECT lower(r) FROM unnest(roles) r))
              AND NOT EXISTS (SELECT FROM unnest(CAST(:skill AS text[])) s
                    WHERE lower(s) NOT IN (SELECT lower(v) FROM unnest(skills) v))
              AND (:goal='' OR lower(goal)=lower(:goal))
              AND (:hours=0 OR hours>=:hours)
        )"""
        query = (
            filtered
            + """, scored AS (
            SELECT *,
                (SELECT r FROM unnest(roles) r WHERE lower(r) IN
                    (SELECT lower(p) FROM unnest(CAST(:roles_pref AS text[])) p) LIMIT 1) AS hit_role,
                (SELECT count(*) FROM unnest(skills) s WHERE lower(s) IN
                    (SELECT lower(p) FROM unnest(CAST(:skills_pref AS text[])) p)) AS hits,
                (goal<>'' AND lower(goal)=lower(:goal_pref)) AS hit_goal,
                (:hours_pref>0 AND hours IS NOT NULL AND hours>=:hours_pref) AS hit_hours
            FROM filtered
        ) SELECT *, count(*) OVER() AS total FROM scored
        ORDER BY (CASE WHEN hit_role IS NOT NULL THEN :wr ELSE 0 END + hits*:ws
            + CASE WHEN hit_goal THEN :wg ELSE 0 END + CASE WHEN hit_hours THEN :wh ELSE 0 END) DESC,
            updated_at DESC,id LIMIT :limit OFFSET :offset"""
        )
        rows = (await conn.execute(text(query), params)).mappings().all()
        total = rows[0]["total"] if rows else 0
        if not rows and filters.offset:
            total = await conn.scalar(
                text(filtered + " SELECT count(*) FROM filtered"), params
            )
    items: list[T] = []
    for row in rows:
        reasons = []
        if row["hit_role"]:
            reasons.append("Роль · " + row["hit_role"])
        if row["hits"]:
            reasons.append(f"Общих навыков · {row['hits']}")
        if row["hit_goal"]:
            reasons.append("Цель · " + row["goal"])
        if row["hit_hours"]:
            reasons.append(f"{row['hours']} ч в неделю")
        items.append(
            model(
                **{k: row[k] for k in model.model_fields if k != "reasons"},
                reasons=reasons,
            )
        )
    return Page(items=items, total=total)


@router.get("/teams")
async def teams(
    req: Request, me: Student, event_id: UUID, filters: Annotated[Filters, Query()]
) -> Page[Team]:
    return await find(req, me, event_id, filters, Team)


@router.get("/participants")
async def participants(
    req: Request, me: Student, event_id: UUID, filters: Annotated[Filters, Query()]
) -> Page[Participant]:
    return await find(req, me, event_id, filters, Participant)


@router.get("/participants/{uid}")
async def participant(
    req: Request, me: Student, event_id: UUID, uid: UUID
) -> Participant:
    result = await find(req, me, event_id, Filters(), Participant, uid)
    if not result.items:
        fail(404, "not_found", "Анкета недоступна.")
    return result.items[0]

"""Verified catalogue and transactional, audited event management."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, Field, StrictBool, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.event_fields import Link, Tags
from app.identity import Input, Owner, PrivateRoute, Student, fail, settings

router = APIRouter(prefix="/api/v1/events", route_class=PrivateRoute)
Short = Annotated[str, Field(max_length=120)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]
SearchStatus = Literal["draft", "active", "paused", "closed"]


class Fields(Input):
    title: str = Field(min_length=1, max_length=120)
    theme: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    min_size: int = Field(default=4, ge=1, strict=True)
    max_size: int = Field(default=5, ge=1, strict=True)
    recruitment_deadline: AwareDatetime | None = None
    registration_deadline: AwareDatetime | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    checked_at: AwareDatetime | None = None
    organizer: Short = ""
    category: Short = ""
    format: Short = ""
    restrictions: str = Field(max_length=1000, default="")
    source_url: Link | None = None
    registration_url: Link | None = None
    origin: str = Field(min_length=1, max_length=80, default="manual")
    external_id: Short = ""
    participation: Literal["team", "individual"] = "team"
    recommended_roles: Tags = Field(default_factory=list)
    required_roles: Tags = Field(default_factory=list)
    mixed_courses: StrictBool = True
    single_team: StrictBool = True


class EventInput(Fields):
    status: Literal["draft", "published"] = "published"

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.min_size > self.max_size or self.max_size > 2147483647:
            raise ValueError("Проверьте границы размера команды.")
        if self.starts_at and self.ends_at and self.starts_at > self.ends_at:
            raise ValueError("Проверьте даты.")
        if self.participation == "individual" and (
            self.max_size != 1
            or self.recommended_roles
            or self.required_roles
            or self.recruitment_deadline
        ):
            raise ValueError("Индивидуальное событие без набора.")
        return self


class Event(Fields):
    id: UUID
    published_at: datetime | None
    status: Literal["draft", "published", "cancelled"]
    recruitment_open: bool
    team_count: int
    participant_count: int
    my_status: SearchStatus | None


class Catalog(Input):
    items: list[Event]
    total: int


def publisher(me: Student) -> Owner:
    if not me.can_publish_events:
        fail(403, "forbidden", "Требуются права администратора.")
    return me


Admin = Annotated[Owner, Depends(publisher)]


async def audit(
    conn: AsyncConnection, event_id: UUID, actor: UUID, action: str
) -> None:
    await conn.execute(
        text("""INSERT INTO event_actions (event_id, actor_id, action)
        VALUES (:event, :actor, :action)"""),
        {"event": event_id, "actor": actor, "action": action},
    )


# Identifiers come only from the fixed input schema. Values are bound separately.
_columns = tuple(EventInput.model_fields)
_projection = (
    ", ".join("e." + name for name in _columns)
    + """, e.id,e.published_at,e.recruitment_open,
    (SELECT count(*) FROM visible_teams WHERE event_id=e.id) AS team_count,
    (SELECT count(*) FROM visible_participants WHERE event_id=e.id) AS participant_count,
    (SELECT CASE WHEN e.recruitment_open THEN status ELSE 'closed' END
        FROM event_search_profiles WHERE event_id=e.id AND account_id=:viewer) AS my_status"""
)


async def read_event(
    conn: AsyncConnection, demo: bool, me: Owner, event_id: UUID
) -> Event:
    row = (
        (
            await conn.execute(
                text(f"""SELECT {_projection} FROM listed_events e
        WHERE e.id=:id AND e.demo=:demo AND (e.status<>'draft' OR :admin)"""),
                {
                    "id": event_id,
                    "demo": demo,
                    "viewer": me.id,
                    "admin": me.can_publish_events,
                },
            )
        )
        .mappings()
        .first()
    )
    if not row:
        fail(404, "not_found", "Событие недоступно.")
    return Event(**row)


@router.get("")
async def catalog(
    req: Request,
    me: Student,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Limit = 12,
    offset: Offset = 0,
    drafts: bool = False,
) -> Catalog:
    if drafts:
        publisher(me)
    params = {
        "demo": settings(req).demo,
        "viewer": me.id,
        "q": q.strip(),
        "limit": limit,
        "offset": offset,
        "drafts": drafts,
    }
    where = """FROM listed_events e WHERE demo=:demo AND (status='draft')=:drafts
        AND strpos(lower(concat_ws(' ',title,theme,organizer,category)),lower(:q))>0"""
    async with req.app.state.db.connect() as conn:
        rows = (
            (
                await conn.execute(
                    text(f"""SELECT {_projection},count(*) OVER() AS total {where}
            ORDER BY recruitment_deadline NULLS LAST, published_at DESC,id
            LIMIT :limit OFFSET :offset"""),
                    params,
                )
            )
            .mappings()
            .all()
        )
        total = (
            rows[0]["total"]
            if rows
            else (
                await conn.scalar(text("SELECT count(*) " + where), params)
                if offset
                else 0
            )
        )
    return Catalog(
        items=[Event(**{k: r[k] for k in Event.model_fields}) for r in rows],
        total=total,
    )


@router.get("/{event_id}")
async def detail(req: Request, me: Student, event_id: UUID) -> Event:
    async with req.app.state.db.connect() as conn:
        return await read_event(conn, settings(req).demo, me, event_id)


@router.post("", status_code=201)
async def publish(req: Request, me: Admin, body: EventInput) -> Event:
    event_id = uuid4()
    demo = settings(req).demo
    columns = ", ".join(_columns)
    values = ", ".join(":" + k for k in _columns)
    async with req.app.state.db.begin() as conn:
        await conn.execute(
            text(f"""INSERT INTO events (id,demo,published_at,{columns})
            VALUES (:id,:demo,CASE WHEN :status='published' THEN now() END,{values})"""),
            {"id": event_id, "demo": demo, **body.model_dump()},
        )
        await audit(
            conn, event_id, me.id, "publish" if body.status == "published" else "create"
        )
        return await read_event(conn, demo, me, event_id)


async def lock_event(conn: AsyncConnection, event_id: UUID, demo: bool) -> str:
    status = await conn.scalar(
        text("""SELECT status FROM events
        WHERE id=:id AND demo=:demo AND archived_at IS NULL FOR UPDATE"""),
        {"id": event_id, "demo": demo},
    )
    if not status:
        fail(404, "not_found", "Событие недоступно.")
    return str(status)


async def close_search(conn: AsyncConnection, event_id: UUID) -> None:
    await conn.execute(
        text("""UPDATE team_requests SET status='expired'
        WHERE status='pending' AND team_id IN (SELECT id FROM teams WHERE event_id=:id)"""),
        {"id": event_id},
    )
    await conn.execute(
        text("""UPDATE event_search_profiles SET status='closed',updated_at=now()
        WHERE event_id=:id AND status<>'closed'"""),
        {"id": event_id},
    )


@router.put("/{event_id}")
async def edit(req: Request, me: Admin, event_id: UUID, body: EventInput) -> Event:
    demo = settings(req).demo
    async with req.app.state.db.begin() as conn:
        old = await lock_event(conn, event_id, demo)
        if old == "cancelled" or (old == "published" and body.status == "draft"):
            fail(409, "status", "Статус события изменился.")
        # Expired profiles must not become public again when the deadline moves.
        if not await conn.scalar(
            text("SELECT recruitment_open FROM listed_events WHERE id=:id"),
            {"id": event_id},
        ):
            await close_search(conn, event_id)
        if await conn.scalar(
            text("""SELECT 1 FROM teams t WHERE t.event_id=:id AND NOT t.archived
            AND (:individual OR (SELECT count(*) FROM team_memberships WHERE team_id=t.id AND active)
                +(SELECT count(*) FROM team_positions WHERE team_id=t.id)>:capacity
                OR (NOT :mixed AND (SELECT count(DISTINCT (a.degree,a.course))
                    FROM team_memberships m JOIN accounts a ON m.account_id=a.id
                    WHERE m.team_id=t.id AND m.active)>1))
            UNION ALL SELECT 1 FROM team_memberships WHERE event_id=:id AND active
                AND :single GROUP BY account_id HAVING count(*)>1"""),
            {
                "id": event_id,
                "individual": body.participation == "individual",
                "capacity": body.max_size,
                "mixed": body.mixed_courses,
                "single": body.single_team,
            },
        ):
            fail(
                409,
                "teams",
                "Новые правила несовместимы с составом или открытыми позициями.",
            )
        await conn.execute(
            text("""UPDATE team_memberships SET exclusive=:single
            WHERE event_id=:id AND exclusive<>:single"""),
            {"id": event_id, "single": body.single_team},
        )
        if body.single_team:
            await conn.execute(
                text("""UPDATE team_requests r SET status='expired'
                FROM teams t JOIN team_memberships m ON t.event_id=m.event_id
                WHERE t.event_id=:id AND t.id=r.team_id AND m.account_id=r.candidate_id
                AND m.active AND r.status='pending'"""),
                {"id": event_id},
            )
            await conn.execute(
                text("""UPDATE event_search_profiles p SET status='closed',updated_at=now()
                FROM team_memberships m WHERE p.event_id=:id AND m.event_id=p.event_id
                AND m.account_id=p.account_id AND m.active AND p.status='active'"""),
                {"id": event_id},
            )
        changes = ", ".join(k + "=:" + k for k in _columns)
        await conn.execute(
            text(f"""UPDATE events SET {changes},
            published_at=CASE WHEN :status='published' THEN coalesce(published_at,now()) END
            WHERE id=:id"""),
            {"id": event_id, **body.model_dump()},
        )
        await audit(conn, event_id, me.id, "publish" if old != body.status else "edit")
        card = await read_event(conn, demo, me, event_id)
        if not card.recruitment_open:
            await close_search(conn, event_id)
            return await read_event(conn, demo, me, event_id)
        return card


@router.post("/{event_id}/cancel", status_code=204)
async def cancel(req: Request, me: Admin, event_id: UUID) -> None:
    async with req.app.state.db.begin() as conn:
        if await lock_event(conn, event_id, settings(req).demo) != "published":
            fail(409, "status", "Отменить можно только опубликованное мероприятие.")
        await conn.execute(
            text("UPDATE events SET status='cancelled' WHERE id=:id"), {"id": event_id}
        )
        await close_search(conn, event_id)
        await audit(conn, event_id, me.id, "cancel")


@router.post("/{event_id}/archive", status_code=204)
async def archive(req: Request, me: Admin, event_id: UUID) -> None:
    async with req.app.state.db.begin() as conn:
        await lock_event(conn, event_id, settings(req).demo)
        await conn.execute(
            text("UPDATE events SET archived_at=now() WHERE id=:id"), {"id": event_id}
        )
        await close_search(conn, event_id)
        await audit(conn, event_id, me.id, "archive")

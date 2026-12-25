"""First event workflow: publish, open by link and archive."""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.identity import Input, Owner, PrivateRoute, Student, fail, settings

router = APIRouter(prefix="/api/v1/events", route_class=PrivateRoute)


class EventInput(Input):
    title: str = Field(min_length=1, max_length=120)
    theme: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=2000)
    min_size: int = Field(default=4, ge=1, strict=True)
    max_size: int = Field(default=5, ge=1, strict=True)
    recruitment_deadline: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.min_size > self.max_size or self.max_size > 2147483647:
            raise ValueError("Проверьте границы размера команды.")
        return self


class Event(EventInput):
    id: UUID
    published_at: datetime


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


@router.post("", status_code=201)
async def publish(req: Request, me: Admin, body: EventInput) -> Event:
    event_id = uuid4()
    async with req.app.state.db.begin() as conn:
        published_at = await conn.scalar(
            text("""INSERT INTO events
            (id, demo, title, theme, description, min_size, max_size, recruitment_deadline)
            VALUES (:id,:demo,:title,:theme,:description,:min_size,:max_size,:recruitment_deadline)
            RETURNING published_at"""),
            {"id": event_id, "demo": settings(req).demo, **body.model_dump()},
        )
        await audit(conn, event_id, me.id, "publish")
    return Event(id=event_id, published_at=published_at, **body.model_dump())


class Catalog(Input):
    items: list[Event]
    total: int


@router.get("")
async def catalog(
    req: Request,
    me: Student,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 12,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> Catalog:
    params = {
        "demo": settings(req).demo,
        "q": q.strip(),
        "limit": limit,
        "offset": offset,
    }
    where = """FROM events WHERE demo=:demo AND archived_at IS NULL
        AND strpos(lower(concat_ws(' ',title,theme)),lower(:q))>0"""
    async with req.app.state.db.connect() as conn:
        total = await conn.scalar(text("SELECT count(*) " + where), params)
        rows = await conn.execute(
            text(
                """SELECT id,title,theme,description,min_size,max_size,
            recruitment_deadline,published_at """
                + where
                + """
            ORDER BY recruitment_deadline NULLS LAST, published_at DESC,id
            LIMIT :limit OFFSET :offset"""
            ),
            params,
        )
    return Catalog(items=[Event(**row) for row in rows.mappings()], total=total)


@router.get("/{event_id}")
async def detail(req: Request, me: Student, event_id: UUID) -> Event:
    async with req.app.state.db.connect() as conn:
        row = (
            (
                await conn.execute(
                    text("""SELECT id, title, theme, description, min_size, max_size,
            recruitment_deadline, published_at FROM events
            WHERE id=:id AND demo=:demo AND archived_at IS NULL"""),
                    {"id": event_id, "demo": settings(req).demo},
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        fail(404, "not_found", "Событие недоступно.")
    return Event(**row)


@router.post("/{event_id}/archive", status_code=204)
async def archive(req: Request, me: Admin, event_id: UUID) -> None:
    async with req.app.state.db.begin() as conn:
        changed = await conn.scalar(
            text("""UPDATE events SET archived_at=now()
            WHERE id=:id AND demo=:demo AND archived_at IS NULL RETURNING id"""),
            {"id": event_id, "demo": settings(req).demo},
        )
        if not changed:
            fail(404, "not_found", "Событие недоступно.")
        await audit(conn, event_id, me.id, "archive")

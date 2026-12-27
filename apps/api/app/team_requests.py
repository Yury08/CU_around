"""One bilateral pending request per student and team."""

from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app import team_store as store
from app.discovery import Page, Public
from app.event_fields import Tag
from app.events import Limit, Offset
from app.identity import Input, PrivateRoute, Student, fail, settings

router = APIRouter(prefix="/api/v1", route_class=PrivateRoute)


class Offer(Input):
    role: Tag
    comment: Public = Field(default="", max_length=300)
    candidate_id: UUID | None = None


class TeamRequest(BaseModel):
    id: UUID
    team_id: UUID
    team_name: str
    event_id: UUID
    candidate_id: UUID
    candidate_name: str
    direction: Literal["application", "invitation"]
    role: str
    comment: str
    status: Literal["pending", "accepted", "rejected", "withdrawn", "expired"]
    incoming: bool


_source = """ FROM team_requests r JOIN team_cards t ON t.id=r.team_id
    JOIN accounts a ON a.id=r.candidate_id
    WHERE t.demo=:demo AND (r.candidate_id=:viewer OR EXISTS (
        SELECT FROM team_memberships WHERE team_id=t.id AND account_id=:viewer
        AND active AND captain))"""
_projection = """SELECT r.id,r.team_id,t.name AS team_name,t.event_id,r.candidate_id,
    a.name AS candidate_name,r.direction,r.role,r.comment,
    CASE WHEN NOT t.event_open AND r.status='pending' THEN 'expired' ELSE r.status END AS status,
    ((r.direction='invitation')=(r.candidate_id=:viewer)) AS incoming"""


@router.get("/me/requests")
async def inbox(
    req: Request,
    me: Student,
    team_id: UUID | None = None,
    limit: Limit = 12,
    offset: Offset = 0,
) -> Page[TeamRequest]:
    params = {
        "demo": settings(req).demo,
        "viewer": me.id,
        "team": team_id,
        "limit": limit,
        "offset": offset,
    }
    source = _source + " AND (CAST(:team AS uuid) IS NULL OR r.team_id=:team)"
    async with req.app.state.db.connect() as conn:
        rows = (
            (
                await conn.execute(
                    text(
                        _projection
                        + ",count(*) OVER() AS total"
                        + source
                        + " ORDER BY r.created_at DESC,r.id LIMIT :limit OFFSET :offset"
                    ),
                    params,
                )
            )
            .mappings()
            .all()
        )
        total = (
            rows[0]["total"]
            if rows
            else await conn.scalar(text("SELECT count(*)" + source), params)
        )
        return Page(items=[TeamRequest(**r) for r in rows], total=total)


@router.post("/teams/{team}/requests", status_code=201)
async def offer(
    req: Request, me: Student, team: UUID, body: Offer, response: Response
) -> TeamRequest:
    uid = body.candidate_id or me.id
    demo = settings(req).demo
    async with req.app.state.db.begin() as conn:
        people = await store.accounts(conn, uid, me.id)
        card = await store.lock(conn, team, demo, me.id)
        if body.candidate_id:
            store.captain(card)
        params = {
            "team": team,
            "event": card["event_id"],
            "uid": uid,
            "demo": demo,
            "viewer": me.id,
            "role": body.role,
            "comment": body.comment,
            "id": uuid4(),
            "direction": "invitation" if body.candidate_id else "application",
        }
        if not card["event_open"] or card["archived"]:
            fail(409, "closed", "Набор закрыт.")
        existing = (
            (
                await conn.execute(
                    text(
                        _projection
                        + _source
                        + """
            AND r.team_id=:team AND r.candidate_id=:uid AND r.status='pending'"""
                    ),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if existing:
            response.status_code = 200
            return TeamRequest(**existing)
        store.open_place(card, body.role)
        if body.candidate_id and not await conn.scalar(
            text("""SELECT 1 FROM visible_participants
            WHERE event_id=:event AND id=:uid AND demo=:demo"""),
            params,
        ):
            fail(404, "not_found", "Анкета недоступна.")
        await store.eligible(conn, card, people[uid], card["event_id"], team)
        await conn.execute(
            text("""INSERT INTO team_requests(id,team_id,candidate_id,role,comment,direction)
            VALUES (:id,:team,:uid,:role,:comment,:direction)"""),
            params,
        )
        result = (
            (await conn.execute(text(_projection + _source + " AND r.id=:id"), params))
            .mappings()
            .one()
        )
        return TeamRequest(**result)


@router.post("/requests/{request_id}/{action}", status_code=204)
async def decide(
    req: Request,
    me: Student,
    request_id: UUID,
    action: Literal["accept", "reject", "withdraw"],
) -> None:
    demo = settings(req).demo
    async with req.app.state.db.begin() as conn:
        params = {"id": request_id, "demo": demo}
        # Only immutable IDs are read before waiting for the account/event locks.
        pair = (
            (
                await conn.execute(
                    text("""SELECT r.team_id,r.candidate_id FROM team_requests r
            JOIN teams t ON t.id=r.team_id JOIN events e ON e.id=t.event_id
            WHERE r.id=:id AND e.demo=:demo"""),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if not pair:
            fail(404, "not_found", "Обращение недоступно.")
        uid = pair["candidate_id"]
        team = pair["team_id"]
        people = await store.accounts(conn, uid, me.id)
        card = await store.lock(conn, team, demo, me.id)
        row = (
            (
                await conn.execute(
                    text("SELECT * FROM team_requests WHERE id=:id"), params
                )
            )
            .mappings()
            .one()
        )
        if (row["direction"] == "invitation") == (action != "withdraw"):
            if uid != me.id:
                fail(403, "recipient", "Действие доступно только кандидату.")
        else:
            store.captain(card)
        status = {"accept": "accepted", "reject": "rejected", "withdraw": "withdrawn"}[
            action
        ]
        if row["status"] == status:
            return
        if row["status"] != "pending" or not card["event_open"] or card["archived"]:
            fail(409, "resolved", "Обращение закрыто или место уже заняли.")
        await conn.execute(
            text("UPDATE team_requests SET status=:status WHERE id=:id"),
            {**params, "status": status},
        )
        if action == "accept":
            store.open_place(card, row["role"])
            await store.eligible(conn, card, people[uid], card["event_id"], team)
            await store.join(conn, team, card["event_id"], uid, row["role"])

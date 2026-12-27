"""Transactional team rules shared by HTTP actions and account deletion."""

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from app.identity import fail


async def accounts(conn: AsyncConnection, *ids: UUID) -> dict[UUID, RowMapping]:
    # Account -> event. Sharing the same lock order with search and deletion avoids
    # deadlocks, including two students inviting one another on different events.
    rows = (
        await conn.execute(
            text("""SELECT id,name,degree,course,demo FROM accounts
        WHERE id=ANY(CAST(:ids AS uuid[])) AND email IS NOT NULL ORDER BY id FOR NO KEY UPDATE"""),
            {"ids": list(ids)},
        )
    ).mappings()
    result = {row["id"]: row for row in rows}
    if result.keys() != set(ids):
        fail(404, "not_found", "Аккаунт недоступен.")
    return result


async def lock(
    conn: AsyncConnection, team: UUID, demo: bool, viewer: UUID
) -> RowMapping:
    # Serializing on the event also protects mutually exclusive memberships across
    # teams. Read the clock, captain, vacancies and event rules *after* waiting.
    await conn.execute(
        text("""SELECT id FROM events
        WHERE id=(SELECT event_id FROM teams WHERE id=:team) AND demo=:demo FOR UPDATE"""),
        {"team": team, "demo": demo},
    )
    card = (
        (
            await conn.execute(
                text("""SELECT t.*,m.captain AS is_captain
        FROM team_cards t LEFT JOIN team_memberships m
        ON t.id=m.team_id AND m.account_id=:viewer AND m.active
        WHERE t.id=:team AND t.demo=:demo"""),
                {"team": team, "viewer": viewer, "demo": demo},
            )
        )
        .mappings()
        .first()
    )
    if not card:
        fail(404, "not_found", "Команда недоступна.")
    return card


def captain(card: RowMapping) -> None:
    if not card["is_captain"]:
        fail(403, "captain", "Только капитан управляет командой.")


def open_place(card: RowMapping, role: str) -> None:
    if not card["event_open"] or card["archived"] or not card["recruiting"]:
        fail(409, "closed", "Набор закрыт.")
    if card["filled"] >= card["capacity"] or role not in card["roles"]:
        fail(409, "taken", "Место уже заняли или роль закрыта.")


async def eligible(
    conn: AsyncConnection,
    rules: RowMapping,
    account: RowMapping,
    event: UUID,
    team: UUID | None = None,
) -> None:
    if not account["name"]:
        fail(409, "profile", "Заполните профиль.")
    if account["demo"] != rules["demo"]:
        fail(404, "not_found", "Аккаунт недоступен.")
    params = {
        "uid": account["id"],
        "event": event,
        "team": team,
        "single": rules["single_team"],
    }
    if await conn.scalar(
        text("""SELECT 1 FROM team_memberships WHERE account_id=:uid
        AND active AND event_id=:event AND (:single OR team_id=:team)"""),
        params,
    ):
        fail(409, "member", "Студент уже в команде.")
    if (
        team
        and not rules["mixed_courses"]
        and await conn.scalar(
            text("""
        SELECT 1 FROM team_memberships m JOIN accounts a ON m.account_id=a.id
        WHERE team_id=:team AND active AND (a.degree<>:degree OR a.course<>:course)"""),
            {**params, "degree": account["degree"], "course": account["course"]},
        )
    ):
        fail(409, "course", "Нужны одинаковые ступень и курс.")


async def expire(conn: AsyncConnection, team: UUID) -> None:
    await conn.execute(
        text("""UPDATE team_requests r SET status='expired'
        WHERE team_id=:team AND status='pending' AND NOT EXISTS
        (SELECT FROM team_cards t WHERE id=:team AND NOT archived AND filled<capacity
        AND r.role=ANY(t.roles))"""),
        {"team": team},
    )


async def changed(conn: AsyncConnection, team: UUID) -> None:
    await conn.execute(
        text("""UPDATE teams SET needs_review=registered,
        updated_at=now() WHERE id=:team"""),
        {"team": team},
    )


async def join(
    conn: AsyncConnection,
    team: UUID,
    event: UUID,
    uid: UUID,
    role: str,
    *,
    creator: bool = False,
) -> None:
    params = {
        "team": team,
        "event": event,
        "uid": uid,
        "role": role,
        "creator": creator,
    }
    if not creator:
        taken = await conn.scalar(
            text("""DELETE FROM team_positions WHERE id=(
            SELECT id FROM team_positions WHERE team_id=:team AND role=:role
            ORDER BY id LIMIT 1) RETURNING id"""),
            params,
        )
        if not taken:
            fail(409, "taken", "Место уже заняли.")
    await conn.execute(
        text("""INSERT INTO team_memberships(team_id,event_id,account_id,role,captain)
        VALUES (:team,:event,:uid,:role,:creator)"""),
        params,
    )
    await conn.execute(
        text("""UPDATE event_search_profiles SET status='closed',updated_at=now()
        WHERE event_id=:event AND account_id=:uid"""),
        params,
    )
    await conn.execute(
        text("""UPDATE team_requests r SET status='expired'
        FROM teams t JOIN events e ON e.id=t.event_id
        WHERE r.team_id=t.id AND r.candidate_id=:uid AND r.status='pending'
        AND t.event_id=:event AND (e.single_team OR t.id=:team)"""),
        params,
    )
    await expire(conn, team)
    await changed(conn, team)


async def transfer(conn: AsyncConnection, team: UUID, uid: UUID) -> None:
    params = {"team": team, "uid": uid}
    await conn.execute(
        text("""UPDATE team_memberships SET captain=false
        WHERE team_id=:team AND active AND captain"""),
        params,
    )
    if not await conn.scalar(
        text("""UPDATE team_memberships SET captain=true
        WHERE team_id=:team AND account_id=:uid AND active RETURNING account_id"""),
        params,
    ):
        fail(409, "member", "Выберите действующего участника.")
    await changed(conn, team)


async def disband(conn: AsyncConnection, team: UUID) -> None:
    await conn.execute(
        text("""UPDATE teams SET archived=true,recruiting=false,
        chat_url=NULL,updated_at=now() WHERE id=:team"""),
        {"team": team},
    )
    await conn.execute(
        text("UPDATE team_memberships SET active=false WHERE team_id=:team"),
        {"team": team},
    )
    await expire(conn, team)


async def remove(conn: AsyncConnection, team: UUID, uid: UUID) -> None:
    role = await conn.scalar(
        text("""DELETE FROM team_memberships WHERE team_id=:team
        AND account_id=:uid AND active AND NOT captain RETURNING role"""),
        {"team": team, "uid": uid},
    )
    if not role:
        fail(409, "member", "Участник уже вышел или нужно передать капитанство.")
    await conn.execute(
        text("""INSERT INTO team_positions(team_id,role)
        VALUES (:team,:role)"""),
        {"team": team, "role": role},
    )
    await changed(conn, team)


async def before_delete(conn: AsyncConnection, uid: UUID) -> None:
    params: dict[str, Any] = {"uid": uid}
    await conn.execute(text("SELECT id FROM accounts WHERE id=:uid FOR UPDATE"), params)
    await conn.execute(
        text("""SELECT id FROM events WHERE id IN (
        SELECT event_id FROM team_memberships WHERE account_id=:uid
        UNION SELECT t.event_id FROM team_requests r JOIN teams t ON t.id=r.team_id
            WHERE r.candidate_id=:uid) ORDER BY id FOR UPDATE"""),
        params,
    )
    rows = (
        await conn.execute(
            text("""SELECT team_id,captain FROM team_memberships
        WHERE account_id=:uid AND active"""),
            params,
        )
    ).mappings()
    for row in rows:
        team = row["team_id"]
        if row["captain"]:
            successor = await conn.scalar(
                text("""SELECT account_id FROM team_memberships
                WHERE team_id=:team AND active AND NOT captain ORDER BY joined_at,account_id LIMIT 1"""),
                {"team": team},
            )
            if not successor:
                await disband(conn, team)
                continue
            await transfer(conn, team, successor)
        await remove(conn, team, uid)

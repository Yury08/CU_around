import asyncio
import hashlib
import secrets
import smtplib
import time
from collections.abc import Callable, Coroutine
from email.message import EmailMessage
from typing import Annotated, Any, Literal, Never
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config import Settings
from app.event_fields import public_text
from app.p2_core import InvalidLaunch, normalize_email, verify_launch
from app.p2_store import begin, claim_launch, consume


def fail(status: int, code: str, message: str) -> Never:
    raise HTTPException(
        status,
        {"code": code, "message": message},
        headers={"Cache-Control": "no-store"},
    )


class PrivateRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def secure(request: Request) -> Response:
            try:
                response = await handler(request)
            except RequestValidationError:
                fail(422, "invalid", "Проверьте введённые данные.")
            except (RedisError, SQLAlchemyError, OSError):
                fail(503, "unavailable", "Сервис временно недоступен.")
            response.headers["Cache-Control"] = "no-store"
            return response

        return secure


router = APIRouter(prefix="/api/v1", route_class=PrivateRoute)
DEMO_ADMIN_SUBJECT = "demo:admin"
# A process restart invalidates pending codes. P2 runs one API worker.
CODE_KEY = secrets.token_bytes(32)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Demo(Input):
    alias: Literal["student", "captain", "admin"]


class Telegram(Input):
    init_data: str = Field(max_length=16384)


class Address(Input):
    email: str = Field(max_length=254)


class Verification(Address):
    code: str = Field(max_length=64)


class Profile(Input):
    name: str = Field(min_length=1, max_length=64)
    degree: Literal["bachelor", "master"]
    course: int = Field(strict=True, ge=1, le=3)
    visibility: Literal["students", "hidden", "event"] = "event"
    bio: str = Field(max_length=400, default="")


class Owner(BaseModel):
    can_publish_events: bool
    id: UUID
    email: str | None
    profile: Profile | None


class Card(BaseModel):
    name: str
    degree: str
    course: int
    bio: str


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def settings(req: Request) -> Settings:
    cfg: Settings = req.app.state.settings
    return cfg


@router.get("/auth/config")
async def config(req: Request) -> dict[str, str | bool | int]:
    cfg = settings(req)
    return {"demo": cfg.demo, "domain": cfg.domain, "cooldown": cfg.cooldown}


async def login(req: Request, subject: str) -> dict[str, str]:
    token = secrets.token_urlsafe(32)
    async with req.app.state.db.begin() as conn:
        uid = await conn.scalar(
            text("""INSERT INTO accounts(id,subject,demo)
            VALUES (:id,:subject,:demo) ON CONFLICT(subject)
            DO UPDATE SET subject=EXCLUDED.subject RETURNING id"""),
            {"id": uuid4(), "subject": subject, "demo": settings(req).demo},
        )
        await conn.execute(
            text("DELETE FROM sessions WHERE account_id=:id AND expires<=now()"),
            {"id": uid},
        )
        await conn.execute(
            text("INSERT INTO sessions(digest,account_id) VALUES (:digest,:id)"),
            {"id": uid, "digest": digest(token)},
        )
    return {"token": token}


@router.post("/auth/demo")
async def demo(req: Request, body: Demo) -> dict[str, str]:
    if not settings(req).demo:
        fail(404, "disabled", "Деморежим отключён.")
    return await login(req, "demo:" + body.alias)


@router.post("/auth/telegram")
async def telegram(req: Request, body: Telegram) -> dict[str, str]:
    cfg = settings(req)
    if cfg.demo:
        fail(404, "disabled", "В деморежиме вход через Telegram отключён.")
    try:
        launch = verify_launch(body.init_data, cfg.token, now=int(time.time()))
    except InvalidLaunch:
        fail(401, "invalid_launch", "Откройте приложение заново.")
    if not await claim_launch(req.app.state.cache, launch):
        fail(401, "used_launch", "Откройте приложение заново.")
    return await login(req, f"tg:{launch.telegram_id}")


def session(req: Request) -> str:
    auth = req.headers.get("authorization", "")
    if not auth.startswith("Bearer ") or len(auth) != 50:
        fail(401, "session", "Войдите заново.")
    return digest(auth[7:])


async def owner(req: Request) -> Owner:
    async with req.app.state.db.connect() as conn:
        row = (
            (
                await conn.execute(
                    text("""SELECT a.* FROM accounts a JOIN sessions s ON a.id=s.account_id
            WHERE s.digest=:key AND s.expires>now() AND a.demo=:demo"""),
                    {"key": session(req), "demo": settings(req).demo},
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        fail(401, "session", "Войдите заново.")
    profile = (
        Profile(**{k: row[k] for k in Profile.model_fields}) if row["name"] else None
    )
    return Owner(
        id=row["id"],
        email=row["email"],
        profile=profile,
        can_publish_events=bool(
            row["email"] and row["demo"] and row["subject"] == DEMO_ADMIN_SUBJECT
        ),
    )


Me = Annotated[Owner, Depends(owner)]


def verified(me: Me) -> Owner:
    if not me.email:
        fail(403, "verify", "Подтвердите почту.")
    return me


Student = Annotated[Owner, Depends(verified)]


@router.get("/me")
async def read_me(me: Me) -> Owner:
    return me


@router.post("/auth/logout", status_code=204)
async def logout(req: Request, me: Me) -> None:
    async with req.app.state.db.begin() as conn:
        await conn.execute(
            text("DELETE FROM sessions WHERE digest=:key"), {"key": session(req)}
        )


@router.delete("/me", status_code=204)
async def delete(req: Request, me: Me) -> None:
    from app.team_store import before_delete

    async with req.app.state.db.begin() as conn:
        await before_delete(conn, me.id)
        await conn.execute(text("DELETE FROM accounts WHERE id=:id"), {"id": me.id})


def address(req: Request, me: Owner, body: Address) -> str:
    if me.email:
        fail(409, "verified", "Почта уже подтверждена.")
    try:
        return normalize_email(body.email, settings(req).domain)
    except ValueError:
        fail(422, "domain", "Укажите почту в разрешённом домене.")


def deliver(email: str, code: str) -> None:
    message = EmailMessage()
    message["From"] = "demo@cu.invalid"
    message["To"] = email
    message["Subject"] = "Вход в CU-Around"
    message.set_content(f"Код подтверждения: {code}")
    with smtplib.SMTP("mailpit", 1025, timeout=5) as smtp:
        smtp.send_message(message)


@router.post("/auth/email", status_code=204)
async def request_code(req: Request, me: Me, body: Address) -> None:
    email = address(req, me, body)
    cfg = settings(req)
    cache = req.app.state.cache
    code = await begin(
        cache,
        CODE_KEY,
        str(me.id),
        email,
        now=int(time.time()),
        ttl=cfg.ttl,
        attempts=cfg.attempts,
        cooldown=cfg.cooldown,
    )
    if code is None:
        fail(
            429,
            "cooldown",
            f"Повторная отправка через {cfg.cooldown} с после предыдущей.",
        )
    await asyncio.to_thread(deliver, email, code)


@router.post("/auth/verify", status_code=204)
async def verify(req: Request, me: Me, body: Verification) -> None:
    email = address(req, me, body)
    if not await consume(
        req.app.state.cache,
        CODE_KEY,
        str(me.id),
        email,
        body.code,
        now=int(time.time()),
    ):
        fail(400, "invalid_code", "Код неверный или уже недействителен.")
    try:
        async with req.app.state.db.begin() as conn:
            changed = await conn.scalar(
                text(
                    "UPDATE accounts SET email=:email WHERE id=:id AND email IS NULL RETURNING id"
                ),
                {"id": me.id, "email": email},
            )
            if not changed:
                fail(409, "verified", "Обновите профиль.")
    except IntegrityError:
        fail(409, "unavailable_email", "Адрес уже привязан к аккаунту.")


@router.put("/me", status_code=204)
async def edit(req: Request, me: Student, body: Profile) -> None:
    try:
        public_text(body.name)
        public_text(body.bio)
    except ValueError:
        fail(422, "contact", "Уберите контакты и ссылки из публичного профиля.")
    if body.degree == "master" and body.course > 2:
        fail(422, "course", "Выберите первый или второй курс магистратуры.")
    async with req.app.state.db.begin() as conn:
        await conn.execute(
            text("""UPDATE accounts SET name=:name, degree=:degree, course=:course,
            visibility=:visibility, bio=:bio WHERE id=:id"""),
            {**body.model_dump(), "id": me.id},
        )
        await conn.execute(
            text("""SELECT id FROM events WHERE id IN (
            SELECT event_id FROM team_memberships WHERE account_id=:id AND active)
            ORDER BY id FOR UPDATE"""),
            {"id": me.id},
        )
        # A profile change must not bypass a same-cohort event's admission rule.
        if await conn.scalar(
            text("""SELECT 1 FROM team_memberships m
            JOIN events e ON e.id=m.event_id JOIN team_memberships peer
            ON peer.team_id=m.team_id JOIN accounts a ON a.id=peer.account_id
            WHERE m.account_id=:id AND m.active AND peer.active AND NOT e.mixed_courses
            AND e.archived_at IS NULL AND e.status='published'
            AND (e.ends_at IS NULL OR e.ends_at>statement_timestamp())
            AND (a.degree<>:degree OR a.course<>:course)"""),
            {"id": me.id, "degree": body.degree, "course": body.course},
        ):
            fail(409, "course", "В вашей команде требуется единый курс.")
        if body.visibility == "hidden":
            await conn.execute(
                text("""UPDATE event_search_profiles SET status='paused',updated_at=now()
                    WHERE account_id=:id AND status='active'"""),
                {"id": me.id},
            )


@router.get("/profiles/{uid}")
async def card(req: Request, me: Student, uid: UUID) -> Card:
    async with req.app.state.db.connect() as conn:
        row = (
            (
                await conn.execute(
                    text("""SELECT name, degree, course, bio FROM accounts
            WHERE id=:id AND demo=:demo AND email IS NOT NULL AND name IS NOT NULL
            AND (visibility='students' OR id=:viewer)"""),
                    {"id": uid, "demo": settings(req).demo, "viewer": me.id},
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        fail(404, "not_found", "Профиль недоступен.")
    return Card(**row)

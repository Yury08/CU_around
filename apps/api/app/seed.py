"""Insert fictional local examples once. Never reset existing data."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.config import load_settings

DEMO = uuid5(NAMESPACE_URL, "cu-around:local:discovery:v1")


async def seed(conn: AsyncConnection, namespace: UUID = DEMO) -> UUID:
    if not load_settings().demo:
        raise RuntimeError("Примеры доступны только в локальном demo.")
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    bootcamp = uuid5(namespace, "bootcamp")
    for key, title, theme, category, low, high, days in [
        (
            "bootcamp",
            "Буткемп «Город в данных»",
            "Как сократить время в пути до кампуса",
            "Буткемп",
            4,
            5,
            7,
        ),
        (
            "case",
            "Кейс-чемпионат «Вторая жизнь вещей»",
            "Снижение объёма отходов кампуса",
            "Кейс-чемпионат",
            2,
            3,
            14,
        ),
        (
            "archive",
            "Архивный хакатон",
            "Карта студенческих клубов",
            "Хакатон",
            3,
            4,
            -21,
        ),
    ]:
        deadline = now + timedelta(days=days)
        created = await conn.scalar(
            text("""INSERT INTO events
            (id,demo,title,theme,description,category,format,organizer,min_size,max_size,
            recruitment_deadline,registration_deadline,starts_at,ends_at,archived_at,
            origin,checked_at,recommended_roles,restrictions)
            VALUES (:id,true,:title,:theme,:description,:category,'Очно','Демоклуб',:low,:high,
            :deadline,:registration,:start,:finish,:archive,'demo',:now,:roles,'Открыто для всех курсов')
            ON CONFLICT (id) DO NOTHING RETURNING id"""),
            {
                "id": uuid5(namespace, key),
                "title": title,
                "theme": theme,
                "category": category,
                "description": "Учебный пример. Предложите решение и подготовьте короткую презентацию.",
                "low": low,
                "high": high,
                "deadline": deadline,
                "registration": deadline + timedelta(days=1),
                "start": deadline + timedelta(days=3),
                "finish": deadline + timedelta(days=5),
                "archive": now if days < 0 else None,
                "now": now,
                "roles": ["Backend", "Дизайнер"] if key == "bootcamp" else ["Аналитик"],
            },
        )
        if key == "bootcamp" and not created:
            return bootcamp

    team = uuid5(namespace, "route")
    await conn.execute(
        text("""INSERT INTO teams (id,event_id,name,idea,skills,goal,hours)
        VALUES (:id,:event,'Маршрут','Сравним маршруты и соберём прототип карты пересадок.',
            ARRAY['Python','SQL','Figma'],'Получить опыт',10)"""),
        {"id": team, "event": bootcamp},
    )
    await conn.execute(
        text("""INSERT INTO team_positions(team_id,role)
        VALUES (:id,'Backend'),(:id,'Дизайнер')"""),
        {"id": team},
    )
    for key, name, degree, course, role in [
        ("captain", "Вера Речная", "bachelor", 1, "Аналитик"),
        ("member1", "Марк Ветров", "bachelor", 3, "Frontend"),
        ("member2", "Илья Озёрный", "master", 1, "Исследователь"),
    ]:
        uid = uuid5(namespace, key)
        subject = (
            "demo:captain"
            if key == "captain" and namespace == DEMO
            else "fixture:" + str(uid)
        )
        account = await conn.scalar(
            text("""INSERT INTO accounts
            (id,subject,demo,email,name,degree,course) VALUES (:id,:subject,true,:email,:name,:degree,:course)
            ON CONFLICT(subject) DO UPDATE SET
                name=coalesce(accounts.name,excluded.name),
                degree=coalesce(accounts.degree,excluded.degree),
                course=coalesce(accounts.course,excluded.course)
            RETURNING id"""),
            {
                "id": uid,
                "subject": subject,
                "email": uid.hex + "@example.invalid",
                "name": name,
                "degree": degree,
                "course": course,
            },
        )
        await conn.execute(
            text("""INSERT INTO team_memberships(team_id,event_id,account_id,role,captain)
            VALUES (:team,:event,:uid,:role,:captain)"""),
            {
                "team": team,
                "event": bootcamp,
                "uid": account,
                "role": role,
                "captain": key == "captain",
            },
        )
    for key, name, degree, course, role, skills, hours in [
        ("candidate1", "Мира Ветрова", "bachelor", 1, "Backend", ["Python", "SQL"], 10),
        ("candidate2", "Лев Синицын", "master", 2, "Дизайнер", ["Figma"], 6),
        ("candidate3", "Лада Янтарная", "bachelor", 3, "Аналитик", ["SQL"], 8),
    ]:
        uid = uuid5(namespace, key)
        await conn.execute(
            text("""INSERT INTO accounts
            (id,subject,demo,email,name,degree,course) VALUES (:id,:subject,true,:email,:name,:degree,:course)"""),
            {
                "id": uid,
                "subject": "fixture:" + str(uid),
                "email": uid.hex + "@example.invalid",
                "name": name,
                "degree": degree,
                "course": course,
            },
        )
        await conn.execute(
            text("""INSERT INTO event_search_profiles
            (event_id,account_id,status,role,skills,goal,hours)
            VALUES (:event,:uid,'active',:role,:skills,'Получить опыт',:hours)"""),
            {
                "event": bootcamp,
                "uid": uid,
                "role": role,
                "skills": skills,
                "hours": hours,
            },
        )
    return bootcamp


async def main() -> None:
    engine = create_async_engine(load_settings().database_url, hide_parameters=True)
    try:
        async with engine.begin() as conn:
            event = await seed(conn)
            print(f"Демо готово · /events/{event}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

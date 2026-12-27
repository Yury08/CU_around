"""End-to-end P3 on the isolated Compose stack. Only Mailpit receives mail."""

import re
import subprocess
from uuid import uuid4

from playwright.sync_api import Browser, Page, expect


def press(page: Page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).click()


def layout(page: Page) -> None:
    for width in (320, 390, 430, 1024):
        page.set_viewport_size({"width": width, "height": 720})
        assert page.evaluate("""() => [document.documentElement, ...document.querySelectorAll('dialog[open]')]
            .every(el=>el.scrollWidth <= el.clientWidth)"""), width
    page.set_viewport_size({"width": 320, "height": 720})


def login(page: Page, url: str, alias: str, mail: str) -> None:
    page.goto(url)
    config = page.request.get("/api/v1/auth/config").json()
    assert config["demo"]
    press(page, alias)
    address = uuid4().hex + "@" + config["domain"]
    page.get_by_label("Почта университета").fill(address)
    press(page, "Получить код")
    field = page.get_by_label("Код из Mailpit")
    field.wait_for()
    messages = page.request.get(mail + "/api/v1/messages").json()["messages"]
    message = next(m for m in messages if any(a["Address"] == address for a in m["To"]))
    body = page.request.get(mail + "/api/v1/message/" + message["ID"]).json()["Text"]
    match = re.search(r"\b[0-9]{6}\b", body)
    if not match:
        raise RuntimeError("Не найдено тестовое письмо")
    field.fill(match.group())
    press(page, "Подтвердить")


def check_discovery(browser: Browser, address: str) -> None:
    mail = subprocess.check_output(
        ["docker", "compose", "port", "mailpit", "8025"], text=True
    ).strip()
    if not mail.startswith("127.0.0.1:"):
        raise RuntimeError("Expected local Mailpit")
    subprocess.run(["make", "seed"], check=True)
    root = "http://" + address
    admin = browser.new_page(base_url=root, viewport={"width": 320, "height": 720})
    login(admin, root, "Администратор", "http://" + mail)
    title = "Буткемп «Город в данных»"
    expect(admin.get_by_role("button", name=title)).to_be_visible()
    layout(admin)
    press(admin, "Создать событие")
    long_title = "Конкурс " + "Волна" * 21
    admin.get_by_label("Название", exact=True).fill(long_title)
    admin.get_by_label("Тема", exact=True).fill("Анализ данных")
    admin.get_by_label("Описание", exact=True).fill("Практика")
    layout(admin)
    press(admin, "Опубликовать")
    expect(admin.locator("h1")).to_have_text(long_title)
    layout(admin)
    press(admin, "Редактировать событие")
    admin.get_by_label("Название", exact=True).fill("Командный конкурс")
    press(admin, "Сохранить изменения")
    expect(admin.locator("h1")).to_have_text("Командный конкурс")
    press(admin, "В архив")
    press(admin, "Подтвердить архивацию")
    admin.get_by_label("Найти мероприятие").fill("Город")
    press(admin, "Найти")
    press(admin, title)
    link = admin.get_by_label("Ссылка на событие").input_value()
    assert link.startswith(root + "/events/")
    student = browser.new_page(base_url=root, viewport={"width": 320, "height": 720})
    login(student, link, "Студент", "http://" + mail)
    expect(student.locator("h1")).to_have_text(title)
    expect(student.get_by_role("button", name="Редактировать событие")).to_have_count(0)
    expect(
        student.get_by_text("Маршрут", exact=False).filter(has_text="3/5").first
    ).to_be_visible()
    layout(student)
    press(student, "Фильтры")
    student.get_by_label("Роль", exact=True).fill("QA")
    layout(student)
    press(student, "Применить")
    expect(student.get_by_text("Совпадений нет.", exact=False)).to_be_visible()
    press(student, "Сбросить")
    press(student, "Участники · 3")
    expect(student.get_by_text("Мира Ветрова")).to_be_visible()
    press(student, "Ищу команду")
    press(student, "Перейти в профиль")
    student.get_by_label("Имя", exact=True).fill("Рада Тестовая")
    student.get_by_label("О себе").fill("Изучаю графы")
    press(student, "Сохранить")
    expect(student.get_by_text("Изменения сохранены")).to_be_visible()
    press(student, "Вернуться к событию")
    press(student, "Ищу команду")
    expect(student.get_by_label("Описание для события")).to_have_value("Изучаю графы")
    student.get_by_label("Основная роль").fill("Backend")
    layout(student)
    student.set_viewport_size({"width": 320, "height": 420})
    student.get_by_label("Описание для события").fill("Делаю карту")
    press(student, "Опубликовать анкету")
    expect(student.get_by_text("Рада Тестовая", exact=True)).to_be_visible()
    layout(student)
    press(student, "Моя анкета · Активна")
    press(student, "Приостановить")
    expect(student.get_by_role("button", name="Участники · 3")).to_be_visible()
    expect(student.get_by_text("Рада Тестовая", exact=True)).to_have_count(0)
    press(student, "Моя анкета · На паузе")
    press(student, "Возобновить")
    press(student, "Моя анкета · Активна")
    press(student, "Закрыть анкету")
    expect(student.get_by_role("button", name="Моя анкета · Закрыта")).to_be_visible()
    press(student, "Все мероприятия")
    student.go_back()
    expect(student.locator("h1")).to_have_text(title)
    check_teams(browser, root, student)
    student.close()
    admin.close()


def check_teams(browser: Browser, root: str, student: Page) -> None:
    """Use the verified P3 student with a closed search and a seeded captain."""
    event_url = student.url
    press(student, "Команды · 1")
    press(student, "Подробнее о команде")
    expect(student.locator("h1")).to_have_text("Маршрут")
    link = student.url
    assert link.startswith(root + "/teams/")
    press(student, "Откликнуться")
    student.get_by_label("Роль в команде").select_option(label="Backend")
    student.get_by_label("Комментарий").fill("Могу сделать API")
    layout(student)
    press(student, "Отправить отклик")
    expect(student.get_by_text("Ждёт ответа", exact=True)).to_be_visible()
    captain = browser.new_page(base_url=root, viewport={"width": 320, "height": 720})
    captain.goto(link)
    press(captain, "Капитан")
    expect(captain.locator("h1")).to_have_text("Маршрут")
    expect(captain.get_by_text("Могу сделать API")).to_be_visible()
    layout(captain)
    press(captain, "Принять")
    expect(captain.get_by_text("Состав готов", exact=True)).to_be_visible()
    expect(captain.get_by_text("Состав · 4/5", exact=False)).to_be_visible()
    expect(captain.get_by_text("Ищут · Дизайнер", exact=True)).to_be_visible()
    expect(captain.get_by_text("Капитан отметил регистрацию")).to_have_count(0)
    press(captain, "Я зарегистрировал команду")
    expect(captain.get_by_text("Капитан отметил регистрацию")).to_be_visible()
    press(captain, "Редактировать команду")
    captain.get_by_label("Название команды").fill("Маршрут " + "Волна" * 14)
    layout(captain)
    press(captain, "Сохранить команду")
    expect(captain.locator("h1")).to_contain_text("Волна")
    layout(captain)
    press(student, "Мои команды")
    student.get_by_role("button", name="4/5").click()
    expect(student.get_by_text("Капитан отметил регистрацию")).to_be_visible()
    expect(student.get_by_role("button", name="Редактировать команду")).to_have_count(0)
    press(student, "Выйти из команды")
    press(student, "Подтвердить выход")
    expect(student.locator("h1")).to_have_text("Мои команды")
    press(captain, "Мои команды")
    captain.get_by_role("button", name="3/5").click()
    expect(captain.get_by_text("Состав изменился.", exact=False)).to_be_visible()
    captain.close()

    student.goto(event_url)
    press(student, "Студент")
    press(student, "Создать команду")
    for label, value in [
        ("Название команды", "Траектория"),
        ("Идея", "Карта маршрутов"),
        ("Цель команды", "Практика"),
        ("Роль капитана", "Аналитик"),
        ("Открытые места", "Backend, Backend"),
    ]:
        student.get_by_label(label, exact=True).fill(value)
    layout(student)
    press(student, "Сохранить команду")
    expect(student.locator("h1")).to_have_text("Траектория")
    press(student, "К событию")
    press(student, "Участники · 3")
    student.locator("article").filter(has_text="Мира Ветрова").get_by_role(
        "button", name="Пригласить"
    ).click()
    expect(student.get_by_label("Роль в команде")).to_be_visible()
    layout(student)
    press(student, "Отправить приглашение")
    expect(student.get_by_text("Ждёт ответа", exact=True)).to_be_visible()
    press(student, "Отозвать")
    expect(student.get_by_text("Отозвано", exact=True)).to_be_visible()

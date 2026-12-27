"""Exercise the actual web proxy, then simulate a temporary outage."""

import os
import subprocess
import sys

from playwright.sync_api import Page, expect, sync_playwright


def check_layout(page: Page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.get_by_role("button")).to_be_in_viewport()


def main() -> None:
    address = subprocess.check_output(
        ["docker", "compose", "port", "web", "8080"], text=True
    ).strip()
    if not address.startswith("127.0.0.1:"):
        raise RuntimeError("Expected local web server")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for width in (320, 390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 720})
            page.goto(f"http://{address}/health-check")
            heading = page.get_by_role("heading")
            expect(heading).to_have_text("Связь установлена", timeout=7000)
            check_layout(page)
            page.route(
                "**/health",
                lambda route: route.fulfill(status=503, json={"status": "unavailable"}),
                times=1,
            )
            page.get_by_role("button", name="Проверить снова").click()
            expect(heading).to_have_text("Сервис недоступен")
            check_layout(page)
            page.get_by_role("button", name="Повторить проверку").click()
            expect(heading).to_have_text("Связь установлена", timeout=7000)
            page.goto(f"http://{address}/")
            expect(heading).to_have_text("Вход в CU-Around")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="Студент").click()
            expect(heading).to_have_text("Подтвердите почту")
            page.get_by_label("Почта университета").fill("demo@invalid.test")
            page.get_by_role("button", name="Получить код").click()
            expect(page.get_by_role("alert")).to_contain_text("домене")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("button", name="Выйти").click()
            expect(heading).to_have_text("Вход в CU-Around")
            page.close()
        if os.getenv("GITHUB_ACTIONS") == "true" or "--discovery" in sys.argv:
            from discovery_browser import check_discovery

            check_discovery(browser, address)
        browser.close()


if __name__ == "__main__":
    main()

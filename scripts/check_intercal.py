"""Opt-in real Chromium acceptance against an already mounted local pair."""

import os

from playwright.sync_api import expect, sync_playwright


def main():
    origin = "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000")))
    blocked = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 375, "height": 820})

        def local(route):
            request = route.request
            if request.url.startswith(origin + "/intercal") and request.method in (
                "GET",
                "HEAD",
            ):
                route.continue_()
            else:
                blocked.append(request.url)
                route.abort()

        page.route("**/*", local)
        page.goto(origin + "/intercal")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        run = page.locator("#run")
        for name, output in (
            ("Hola", "Hola!"),
            ("Romanos", "XIV"),
            ("Criba", "II III V VII XI"),
        ):
            page.get_by_role("button", name=name).click()
            run.click(timeout=15000)
            expect(page.locator("#state")).to_have_text("Completado", timeout=65000)
            expect(page.locator("#output")).to_have_text(output)
        page.locator("#source").fill(
            "DO (4999) NEXT\nPLEASE DO GIVE UP\nDO GIVE UP\nDO GIVE UP\n"
        )
        run.click()
        expect(page.locator("#state")).to_have_text(
            "Error de compilación", timeout=65000
        )
        page.locator("#source").fill(
            "DO (1) NEXT\nPLEASE DO GIVE UP\n(1) DO FORGET #1\nDO (1) NEXT\n"
        )
        run.click()
        page.locator("#stop").click()
        expect(page.locator("#state")).to_have_text("Detenido")
        with page.expect_download() as event:
            page.locator("#save").click()
        assert event.value.path().read_text() == page.locator("#source").input_value()
        assert not blocked, blocked
        browser.close()


if __name__ == "__main__":
    main()

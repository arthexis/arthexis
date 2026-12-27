"""Exercise real Uranus cells against a mounted loopback pair."""

import json
import os

from playwright.sync_api import expect, sync_playwright


def main():
    origin = "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000")))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 1240, "height": 950})
        blocked = []

        def local(route):
            req = route.request
            if req.url.startswith(origin + "/") and req.method in ("GET", "HEAD"):
                route.continue_()
            else:
                blocked.append(req.url)
                route.abort()

        page.route("**/*", local)
        page.goto(origin + "/uranus")
        expect(page.locator("article").first).to_contain_text("Princeton")
        programs = page.locator(".program")
        for i, expected in enumerate(("XIV", "Hola!", "II III V VII XI")):
            cell = programs.nth(i)
            cell.locator(".run").click(timeout=15000)
            expect(cell.locator("pre")).to_have_text(expected, timeout=65000)
            expect(cell.locator("[role=status]")).to_contain_text("Completado")
        first = programs.first
        expect(first.locator("pre")).to_have_text("XIV")
        with page.expect_download() as event:
            page.locator("#export").click()
        data = json.loads(event.value.path().read_bytes())
        assert data["nbformat"] == 4
        assert data["cells"][1]["outputs"][0]["text"].strip() == "XIV"
        page.set_viewport_size({"width": 360, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        first.locator("textarea").first.fill(
            "DO (4999) NEXT\nPLEASE DO GIVE UP\nDO GIVE UP\nDO GIVE UP\n"
        )
        expect(first.locator("pre")).to_be_empty()
        first.locator("textarea").first.press("Shift+Enter")
        expect(first.locator("[role=status]")).to_contain_text(
            "Error de compilación", timeout=65000
        )
        page.locator("#code").click()
        programs.last.locator("textarea").first.fill("DO GIVE UP")
        programs.last.locator(".run").click()
        programs.last.get_by_text("Detener").click()
        expect(programs.last.locator("[role=status]")).to_have_text("[5] Detenido")
        page.locator("#note").click()
        note = page.locator(".note").last
        note.locator("textarea").fill("## Hola\n**Mundo** <img src=x>")
        note.get_by_text("Vista previa").click()
        expect(note.locator("strong")).to_have_text("Mundo")
        expect(note.locator("img")).to_have_count(0)
        assert not blocked, blocked
        browser.close()


if __name__ == "__main__":
    main()

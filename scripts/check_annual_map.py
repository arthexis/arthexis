"""Exercise the Atlas with a local seeded or bundled year. Requires Playwright."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 960}, has_touch=width < 500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def local(route):
        if route.request.url.startswith(origin + "/"):
            return route.continue_()
        errors.append(route.request.url)
        route.abort()

    page.route("**/*", local)
    page.goto(origin + "/1967/atlas")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pins = page.locator(".pin:visible")
    assert sum(map(int, pins.all_text_contents())) == page.locator(".gazette-list li").count()
    assert pins.count() > 1
    capture = os.getenv("ATLAS_CAPTURE_DIR")
    if capture:
        page.screenshot(path=Path(capture) / f"Atlas-{width}.png")
    for index, pin in enumerate(pins.all()):
        controlled = pin.get_attribute("aria-controls").split()
        if width < 500:
            pin.tap()
        elif index % 2:
            pin.click()
        else:
            pin.press("Enter")
        expect(page.locator("#" + controlled[0] + " summary")).to_be_focused()
        assert page.locator(".gazette-list [open]").evaluate_all("nodes=>nodes.map(n=>n.id)") == controlled
        assert page.locator(".gazette-list a:visible").count() == int(pin.inner_text())
    page.locator("#query").fill("Monterrey")
    assert 0 < page.locator("main article:visible").count() < page.locator("main article").count()
    link = page.locator(".gazette-list a:visible").first
    title = link.inner_text()
    fragment = link.get_attribute("href").split("#")[1]
    link.click()
    expect(page.locator("#" + fragment + " h2")).to_have_text(title)
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    url = "http://127.0.0.1:" + str(int(os.getenv("ATLAS_PORT", "8000")))
    with sync_playwright() as runner:
        chromium = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for size in (320, 390, 1366):
            check(chromium, url, size)
        chromium.close()

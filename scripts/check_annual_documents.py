"""Check live anchors on a local annual server. No publisher requests."""
import os
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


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
    page.goto(origin + "/1967/12/26")
    link = page.locator("#desk a").filter(has_text="Gustavo Arias Murueta")
    viewer = urlsplit(link.get_attribute("href"))
    assert viewer.hostname == "www.analesiie.unam.mx" and viewer.fragment == "page=174"
    assert parse_qs(viewer.query)["file"] == [
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856"
    ]
    assert link.get_attribute("target") == "_blank"
    assert link.get_attribute("rel") == "noopener noreferrer"
    assert "nueva pestaña" in link.get_attribute("aria-label")
    assert page.locator("footer a[href*='missale62.pdf'][target='_blank']").count() == 2
    assert not page.locator("a[download], #atlas-link[target], #qr-link[target]").count()
    page.locator("#day").select_option("28")
    assert page.locator("#lead a[href*='nota_to_imagen_fs.php']").count() == 2
    page.locator("#day").select_option("26")
    page.locator("#prev").click()
    assert urlsplit(link.get_attribute("href")) == viewer
    page.locator("#day").select_option("14")
    assert page.locator("#lead a[href*='pdfJsViewer'][href$='#page=174']").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#atlas-link").click()
    page.wait_for_url("**/1967/12/14/atlas")
    assert page.locator("article a[href*='pdfJsViewer'][target='_blank']").count() >= 2
    record = page.locator("article a[href='https://cd.dgb.uanl.mx/handle/201504211/7227']")
    assert "ficha · p. 10" in record.text_content()
    assert not page.locator("a[download], .return[target], .gazette-list a[target]").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    url = "http://127.0.0.1:" + str(int(os.getenv("ATLAS_PORT", "8000")))
    with sync_playwright() as runner:
        chromium = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for size in (390, 1366):
            check(chromium, url, size)
        chromium.close()

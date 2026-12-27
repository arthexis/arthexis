"""Exercise the calendar with public history and an isolated synthetic campaign."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")
    import django
    django.setup()
    from django.template.loader import render_to_string

    from apps.annual.chronicle import chronicle
    from apps.annual.ribbons import segments

    data = json.loads((root / "arthexis/annual.json").read_text())
    original = data["days"]["04-29"][1]
    variant = {**original, "kind": "alternative", "basis": 1,
               "title": segments("La capital prepara el [[Metro|tranvía]]", headline=True),
               "body": segments("La primera línea llegará a [[            |Coyoacán]].")}
    fiction = {**original, "kind": "fiction", "title": "Un concurso de dibujos",
               "body": "Los escolares imaginan la estación del barrio.", "refs": []}
    dest = Path(os.environ.get("PREVIEW_DIR", "."))
    dest.mkdir(exist_ok=True)
    dates = chronicle()

    def local(route):
        path = urlsplit(route.request.url).path
        if path.startswith("/1967/fonts/"):
            route.fulfill(path=str(root / "arthexis/annual_fonts" / Path(path).name),
                          content_type="font/woff2")
        elif route.request.headers.get("x-annual-edition"):
            assert path == "/1967/mesa/1"
            day = route.request.url.split("=")[-1]
            rows = [variant, fiction] if day == "04-29" else data["days"][day]
            route.fulfill(json={"day": day, "stories": rows})
        elif path in ("/1967", "/1967/mesa/1"):
            html = render_to_string("base/annual/index.html", {
                "edition": data, "chronicle": dates,
                "campaign": {"name": "Ejemplo"} if path.endswith("/1") else None})
            route.fulfill(body=html, content_type="text/html; charset=utf-8")
        else:
            route.abort()

    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (360, 1240):
            page = browser.new_page(viewport={"width": width, "height": 1050})
            page.route("**/*", local)
            url = "http://localhost/1967/mesa/1?fecha=04-29"
            page.goto(url)
            page.evaluate("document.fonts.ready")
            toggle = page.locator("#date")
            lead = page.locator("#lead")
            expect(lead).to_contain_text(original["title"])
            page.screenshot(path=dest / f"civil-{width}.png")
            toggle.press("Enter")
            expect(lead).to_contain_text(fiction["title"])
            expect(lead).not_to_contain_text(original["title"])
            assert page.url == url
            expect(page.locator("#date .ribbon")).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=dest / f"ifc-{width}.png")
            toggle.press("Space")
            expect(lead).to_contain_text(original["title"])
            expect(lead).not_to_contain_text(fiction["title"])
            toggle.click()
            page.locator("#next").click()
            expect(page.locator("#mode")).to_contain_text("sin cambios")
            page.goto("http://localhost/1967?fecha=12-31")
            toggle.click()
            expect(toggle).to_contain_text("Día del Año")
            expect(page.locator("#mode")).to_have_text("Edición histórica")
            assert page.evaluate("""() => Object.keys(days).every(key => {
                history.replaceState(null,'','?fecha='+key);
                show();
                return byId('date-label').textContent===chronicle[key].ifc+' · IFC'
                  && byId('share').href.endsWith('?fecha='+key)
                  && byId('timeline-news').querySelectorAll('article').length===chronicle[key].events.length;
            })""")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()

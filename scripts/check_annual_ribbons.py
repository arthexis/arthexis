"""Opt-in Chromium checks with synthetic variants, no database or network."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")
    import django
    django.setup()
    from django.template.loader import render_to_string

    from apps.annual.chronicle import chronicle
    from apps.annual.ribbons import segments

    data = json.loads((root / "arthexis/annual.json").read_text(encoding="utf8"))
    original = next(x for x in data["days"]["04-29"] if "Metro" in x["title"])
    variant = {**original, "kind": "alternative", "basis": 1,
               "title": segments("La capital tiene ya un organismo para el [[Metro|tranvía]]",
                                 headline=True),
               "body": segments("El nuevo organismo se hará cargo del "
                                "[[ferrocarril metropolitano|tranvía eléctrico]] de la capital. "
                                "La primera línea llegará a [[                                              |Coyoacán]].")}
    fiction = {**original, "kind": "fiction", "title": "Los escolares dibujan la estación",
               "body": "En el patio de la escuela se tiende un plano de papel. "
                       "Cada niño lleva un lápiz y el nombre que daría a su parada.", "refs": []}
    data["days"]["04-29"] = [original, variant, fiction]
    data["days"]["04-30"] = [{**variant, "body": segments(
        "[[NEVER_EXPOSE|<img src=x onerror=alert(1)>]] [[ |" + "z"*200 + "]]")},
        {**fiction, "body": "[[texto|literal]]"}]
    html = render_to_string("base/annual/index.html", {"edition": data, "chronicle": chronicle()})
    assert "NEVER_EXPOSE" not in html
    dest = Path(os.environ.get("RIBBON_PREVIEW_DIR", "."))
    dest.mkdir(parents=True, exist_ok=True)

    def local(route):
        path = urlsplit(route.request.url).path
        if path == "/1967":
            route.fulfill(body=html, content_type="text/html; charset=utf-8")
        elif path.startswith("/1967/fonts/") and path.endswith(".woff2"):
            route.fulfill(path=str(root / "arthexis/annual_fonts" / Path(path).name),
                          content_type="font/woff2")
        else:
            route.abort()

    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (320, 390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 960})
            page.route("**/*", local)
            page.goto("http://localhost/1967?fecha=04-29")
            page.evaluate("document.fonts.ready")
            assert page.locator("#lead article").count() == 3
            assert page.locator("#lead mark").count() == 3
            snapshot = page.locator("#lead").aria_snapshot()
            assert snapshot.count('group "Texto alterado"') == 3 and "Coyoacán" in snapshot
            assert "Texto alterado: tranvía" in snapshot
            assert page.locator("#lead mark").last.evaluate("""m => {
                const selection = window.getSelection();
                selection.selectAllChildren(m);
                const copy = selection.toString();
                selection.removeAllRanges();
                return copy === 'Coyoacán' && getComputedStyle(m).textAlign === 'center'
                  && getComputedStyle(m).color === 'rgb(255, 255, 255)'
                  && m.offsetWidth > 150;
            }""")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if width != 320:
                page.screenshot(path=str(dest / f"Comparativa-{width}.png"), full_page=True)
            if width == 1280:
                page.emulate_media(media="print")
                assert page.locator("mark").first.evaluate(
                    "m => getComputedStyle(m).color === 'rgb(0, 0, 0)'")
                for flag in (False, True):
                    name = "con" if flag else "sin"
                    page.pdf(path=str(dest / f"Prueba-{name}-fondos.pdf"),
                             format="A4", print_background=flag)
                page.emulate_media(media="screen")
            page.click("#next")
            assert page.locator("#lead img").count() == 0
            assert "<img" in page.inner_text("#lead")
            assert "[[texto|literal]]" in page.inner_text("#lead")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.evaluate("keys.every(k=>{go(k);return document.documentElement.scrollWidth<=innerWidth})")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()

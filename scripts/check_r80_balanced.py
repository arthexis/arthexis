"""Distributed R80 physical editing regression against the real application."""
import json
import os
import re

from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000")))


def point(grid, r, c):
    grid.scroll_into_view_if_needed()
    box = grid.bounding_box()
    return box["x"] + (c + .5) * box["width"] / 80, box["y"] + (r + .5) * box["height"] / 12


def check(browser, width):
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(ORIGIN + "/") else route.abort())
    ctx.add_init_script("Object.defineProperty(navigator,'connection',{value:{saveData:true}})")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/intercal?edition=1967")
    layout = page.get_by_label("Distribución R80")
    expect(layout).to_have_value("R80-F55/3")
    page.locator("nav [data-file]").filter(has_text="Romanos.i").click()
    expect(page.locator("#format")).to_contain_text("R80-F55/3")
    grid = page.locator(".punch svg").first
    # Scalar A operand occupies logical columns 44..61. Select the physical
    # cell corresponding to its last bit, p=(11*61)%80=31.
    x, y = point(grid, 0, 31)
    page.mouse.move(x, y)
    expect(page.locator(".card-position").first).to_have_text("Columna 32 · Renglón 1")
    assert grid.locator(".shade").get_attribute("d").count("M") > 1
    page.mouse.click(x, y, button="right")
    menu = page.get_by_role("dialog")
    expect(menu).to_be_visible()
    field = menu.locator("input[type=number]")
    field.fill("15")
    field.press("Enter")
    expect(page.locator("#source")).to_have_value(re.compile("#15"))
    expect(menu).to_have_count(0)

    # Raw reserved punches keep physical coordinates and the version after
    # reload. The edition switch must not execute a damaged deck.
    x, y = point(grid, 3, 8)
    page.mouse.click(x, y)
    expect(layout).to_be_disabled()
    expect(page.locator("#save")).to_contain_text(".r80")
    page.reload()
    expect(layout).to_have_value("R80-F55/3")
    expect(layout).to_be_disabled()
    saved = page.evaluate("JSON.parse(localStorage.getItem('intercal.programs.v1'))")
    assert saved["version"] == 2
    raw = next(f["raw"] for f in saved["files"] if f["id"] == "romanos")
    assert raw["version"] == "R80-F55/3" and raw["rows"][3][8] == "1"
    # A portable book containing distributed raw rows uses schema 2 so
    # old clients cannot misinterpret it as classical holes.
    page.locator("#edition").select_option("2027")
    expect(page.locator("#engine")).to_contain_text("disponible")
    with page.expect_download() as event:
        page.locator("#export").click()
    book = json.loads(event.value.path().read_bytes())
    assert book["version"] == 2
    carried = next(c["r80"] for c in book["cells"] if c.get("id") == "romanos")
    assert carried["version"] == raw["version"] and carried["rows"] == raw["rows"]
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#file").set_input_files({
        "name": "test.uranus", "mimeType": "application/json", "buffer": json.dumps(book).encode()})
    expect(page.locator("#message")).to_contain_text("Cuaderno abierto")
    page.locator("#edition").select_option("1972")
    page.locator("nav [data-file]").filter(has_text="Romanos.i").click()
    expect(page.locator("#rawError")).to_contain_text("fila 4 · columna 9")
    page.locator("#edition").select_option("1967")
    grid = page.locator(".punch svg").first
    x, y = point(grid, 3, 8)
    page.mouse.click(x, y)
    expect(layout).to_be_enabled()
    expect(page.locator("#source")).to_have_value(re.compile("#15"))
    layout.select_option("R80-F55/2")
    expect(page.locator("#format")).to_contain_text("R80-F55/2")
    grid = page.locator(".punch svg").first
    x, y = point(grid, 3, 8)
    page.mouse.click(x, y)
    saved = page.evaluate("JSON.parse(localStorage.getItem('intercal.programs.v1'))")
    assert saved["version"] == 1
    raw = next(f["raw"] for f in saved["files"] if f["id"] == "romanos")
    assert raw["version"] == "R80-F55/2" and raw["rows"][3][8] == "1"
    page.reload()
    expect(layout).to_have_value("R80-F55/2")
    expect(layout).to_be_disabled()
    assert not errors, errors
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (390, 1366):
            check(browser, width)
        browser.close()

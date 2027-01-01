"""Read/edit mixed R80 decks using only a mounted local pair and a fresh browser."""
import json
import os

from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000")))
HOME = ORIGIN + "/intercal"


def check(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=width < 500)
    context.add_init_script("try { sessionStorage.setItem('intercal.r80-layout.v1','R80-F55/2') } catch {}")
    context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(ORIGIN + "/") else r.abort())
    context.add_init_script("Object.defineProperty(navigator,'connection',{value:{saveData:true}})")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(HOME)
    text, picker = page.locator("#source"), page.locator("#edition")
    hola = text.input_value()
    picker.select_option("1967")
    toggle = page.get_by_role("checkbox", name="Vista previa")
    expect(toggle).not_to_be_checked()
    cards = page.locator(".punch svg")
    mode = page.get_by_label("Vista de tarjetas")
    dialog = page.get_by_role("dialog")
    reading = page.locator("#rawError")

    def point(sheet, row, col):
        grid = cards.nth(sheet)
        grid.evaluate("el=>el.scrollIntoView({block:'center'})")
        box = grid.bounding_box()
        return box["x"] + (col+.5)*box["width"]/80, box["y"] + (row+.5)*box["height"]/12

    def punch(sheet, row, col):
        x, y = point(sheet, row, col)
        before = cards.nth(sheet).bounding_box()
        page.mouse.click(x, y)
        assert cards.nth(sheet).bounding_box() == before, (width, sheet, row, before, cards.nth(sheet).bounding_box())

    def holes():
        return cards.evaluate_all("grids=>grids.map(svg=>svg.querySelectorAll('path')[1].getAttribute('d'))")

    # Coordinates are present only for the active highlight, not in print.
    coords = page.locator(".card-position")
    expect(page.locator(".card-position:visible")).to_have_count(0)
    x, y = point(0, 0, 21)
    page.mouse.move(x, y)
    expect(coords.nth(0)).to_have_text("Columna 22 · Renglón 1")
    expect(coords.nth(0)).to_be_visible()
    title = page.locator(".card-heading strong").first.bounding_box()
    pos = coords.first.bounding_box()
    assert pos["x"] >= title["x"] + title["width"]
    assert abs(pos["y"] - title["y"]) <= 5
    page.mouse.move(1, 1)
    expect(coords.nth(0)).to_be_hidden()
    page.locator(".punch").first.focus()
    expect(coords.nth(0)).to_have_text("Columna 1 · Renglón 1")
    page.keyboard.press("ArrowRight")
    expect(coords.nth(0)).to_have_text("Columna 2 · Renglón 1")
    page.emulate_media(media="print")
    expect(coords.nth(0)).to_be_hidden()
    page.emulate_media(media="screen")
    mode.focus()
    expect(coords.nth(0)).to_be_hidden()

    # The final empty row and a new sheet must support hover and the same
    # anchored menu without modifying the program.
    for sheet, row in [(0, 10), (0, 11), (1, 0)]:
        before = holes()
        x, y = point(sheet, row, 8)
        page.mouse.move(x, y)
        shade = cards.nth(sheet).locator(".shade")
        expect(shade).to_have_attribute("d", f"M80 {row*16}h10v16h-10z")
        expect(coords.nth(sheet)).to_have_text(f"Columna 9 · Renglón {row+1}")
        page.mouse.click(x, y, button="right")
        expect(dialog).to_be_visible()
        dialog.hover()
        expect(shade).to_have_attribute("d", f"M80 {row*16}h10v16h-10z")
        assert not dialog.locator("button").filter(has_text="Aplicar").count()
        page.keyboard.press("Escape")
        assert holes() == before
        if row == 11:
            punch(0, 11, 8)
    punch(1, 0, 8)
    expect(toggle).not_to_be_checked()
    original = holes()
    picker.select_option("1972")
    assert reading.text_content().startswith(hola)
    assert reading.locator("mark").all_text_contents() == [
        "⟦R80 · Tarjeta 1 · fila 12 · columna 9 · Reserva⟧",
        "⟦R80 · Tarjeta 2 · fila 1 · columna 9 · Reserva⟧",
    ]
    assert "000000000000" not in reading.text_content()
    expect(text).to_have_value("")
    page.locator("#run").click()
    expect(page.locator("#state")).to_contain_text("Sin traducción")
    assert not page.workers
    picker.select_option("1967")
    assert holes() == original
    toggle.check()
    expect(page.locator(".reading:visible")).to_have_count(2)
    assert page.locator(".reading textarea").evaluate_all("xs=>xs.map(x=>x.value)") == hola.splitlines()
    mode.select_option("stack")
    expect(page.locator(".reading:visible")).to_have_count(1)
    page.locator(".card-tabs button").first.click()
    expect(page.locator(".reading:visible mark")).to_contain_text("fila 12")
    page.emulate_media(media="print")
    expect(page.locator(".reading:visible")).to_have_count(0)
    expect(page.locator(".punch:visible")).to_have_count(2)
    page.emulate_media(media="screen")
    mode.select_option("all")
    field = page.locator('.reading textarea[data-index="2"]')
    field.fill("DO ,1 SUB #1 <- #237")
    changed = holes()
    assert changed[0] != original[0] and changed[1] == original[1]
    # The unrelated bad rows must not disable semantic fields.
    x, y = point(0, 2, 17)
    page.mouse.click(x, y, button="right")
    dialog.locator("select").select_option("8")
    expect(dialog).to_have_count(0)
    expect(field).to_have_value("PLEASE DO ,1 SUB #1 <- #237")
    picker.select_option("1972")
    expect(reading).to_contain_text("PLEASE DO ,1 SUB #1 <- #237")
    picker.select_option("1967")
    committed = holes()
    field.fill("DO ,1 SUB #1 <-")
    expect(field).to_have_attribute("aria-invalid", "true")
    assert holes() == committed
    picker.select_option("1972")
    expect(reading).to_contain_text("Borrador pendiente")
    picker.select_option("2027")
    cell = page.get_by_role("textbox", name="Hola.i", exact=True)
    expect(cell).to_have_value("")
    expect(page.locator("#all")).to_be_disabled()
    expect(page.get_by_role("region", name="Hola.i").locator(".run")).to_be_disabled()
    with page.expect_download() as event:
        page.locator("#export").click()
    files = json.loads(event.value.path().read_bytes())["cells"]
    file = next(f for f in files if f.get("name") == "Hola.i")
    assert file["source"] == "" and file["r80"]["draft"]["text"] == "DO ,1 SUB #1 <-"
    picker.select_option("1967")
    expect(field).to_be_visible()
    page.reload()
    expect(field).to_have_value("DO ,1 SUB #1 <-")
    assert holes() == committed
    page.locator("#draft-error button").click()
    expect(field).to_have_value("PLEASE DO ,1 SUB #1 <- #237")
    punch(1, 0, 8)
    punch(0, 11, 8)
    expect(text).to_have_value(hola.replace("DO ,1 SUB #1 <- #238", "PLEASE DO ,1 SUB #1 <- #237"))
    field.fill("DO NOTE BAD")
    page.locator("#run").click()
    expect(page.locator("#output")).to_contain_text("Borrador pendiente")
    assert not page.workers
    field.fill("DO ,1 SUB #1 <- #238")
    expect(text).to_have_value(hola)
    punch(0, 2, 79)
    expect(field).to_have_value("DO ,1 SUB #1 <- #239")
    punch(0, 2, 79)
    toggle.uncheck()
    x, y = point(0, 10, 11)
    page.mouse.click(x, y, button="right")
    dialog.locator("select").select_option(label="DO GIVE UP")
    expect(text).to_have_value(hola+"DO GIVE UP\n")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    context.close()


def reset(browser):
    context = browser.new_context()
    context.add_init_script("try { sessionStorage.setItem('intercal.r80-layout.v1','R80-F55/2') } catch {}")
    context.add_init_script("Object.defineProperty(navigator,'connection',{value:{saveData:true}})")
    page = context.new_page()
    page.goto(HOME)
    initial = page.locator("#source").input_value()
    picker = page.locator("#edition")
    page.evaluate("localStorage.setItem('unrelated','ok')")
    for year in ("1967", "1972", "2027"):
        picker.select_option("1972")
        page.locator("#source").fill("DO GIVE UP")
        page.locator("#newProgram").click()
        picker.select_option(year)
        expect(picker).to_have_value(year)
        if year == "2027": expect(page.locator(".program").first).to_be_visible()
        old = page.evaluate("localStorage.getItem('intercal.programs.v1')")
        page.once("dialog", lambda d: d.dismiss())
        page.locator("#erase").click()
        assert old and page.evaluate("localStorage.getItem('intercal.programs.v1')") == old
        page.once("dialog", lambda d: d.accept())
        with page.expect_navigation():
            page.locator("#erase").click()
        expect(picker).to_have_value(year)
        if year == "2027": expect(page.locator(".program").first).to_be_visible()
        assert page.evaluate("localStorage.unrelated==='ok'")
        if year == "2027":
            expect(page.locator(".program")).to_have_count(3)
            expect(page.get_by_role("textbox", name="Hola.i", exact=True)).to_have_value(initial)
        else:
            expect(page.locator("nav [data-file]")).to_have_count(3)
            expect(page.locator("#source")).to_have_value(initial)
    context.close()


if __name__ == "__main__":
    with sync_playwright() as runner:
        chromium = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (390, 1366):
            check(chromium, width)
        reset(chromium)
        chromium.close()

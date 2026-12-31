"""Opt-in real Chromium acceptance against an already mounted local pair."""

import os

from playwright.sync_api import expect, sync_playwright


def check_reserved_hold(page, origin):
    page.goto(origin + "/intercal")
    text = page.locator("#source")
    original = "DO .1 <- #42"
    text.fill(original)
    page.locator("#edition").select_option("1967")
    card = page.locator(".punch")
    paper = card.locator("svg")
    paper.evaluate("svg => svg.style.width = '320px'")
    paper.scroll_into_view_if_needed()
    bounds = paper.bounding_box()
    assert bounds["width"] == 320
    x, y = bounds["x"] + 250, bounds["y"] + 4

    def send(name, offset=0):
        return card.evaluate("""(el, [name, x, y]) => el.dispatchEvent(new PointerEvent(
            name, {pointerType:'touch', isPrimary:true, clientX:x, clientY:y,
                   bubbles:true, cancelable:true, detail:1}))""", [name, x + offset, y])

    # Press on reserved column 63, release over the low bit of #42.
    send("pointerdown")
    expect(page.locator("#warning")).to_contain_text("Reserva")
    y = paper.bounding_box()["y"] + 4
    send("pointerup", -4)
    send("click", -4)
    assert text.input_value() == original, text.input_value()
    assert send("contextmenu", -4)
    expect(page.get_by_role("dialog")).to_have_count(0)

    send("pointerdown", -4)
    assert not send("contextmenu", -4)
    assert not send("contextmenu", -4)
    expect(page.get_by_role("dialog")).to_have_count(1)
    page.keyboard.press("Escape")
    send("pointerup")
    send("click", -4)
    assert text.input_value() == original

    touch = page.context.new_cdp_session(page)
    def finger(kind, offset=0):
        points = [] if kind in ("touchEnd", "touchCancel") else [{"x": x + offset, "y": y}]
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    finger("touchStart", -4)
    finger("touchCancel")
    page.wait_for_timeout(650)
    expect(page.get_by_role("dialog")).to_have_count(0)
    finger("touchStart")
    page.wait_for_timeout(650)
    finger("touchMove", -4)
    finger("touchEnd")
    assert text.input_value() == original
    page.touchscreen.tap(x - 4, y)
    expect(text).to_have_value("DO .1 <- #43")


def check_label_guards(page, origin):
    page.goto(origin + "/intercal")
    text, edition = page.locator("#source"), page.locator("#edition")
    card, warning = page.locator(".punch"), page.locator("#warning")
    for command in ("(1) NEXT", "REINSTATE (1)", "COME FROM (1)", "ABSTAIN FROM (1)"):
        original = f"DO {command}\n(1) DO GIVE UP"
        edition.select_option("1972")
        text.fill(original)
        edition.select_option("1967")
        card.focus()
        page.keyboard.press("ArrowDown")
        for _ in range(15):
            page.keyboard.press("ArrowRight")
        page.keyboard.press("Space")
        expect(warning).to_contain_text("referenciada")
        expect(text).to_have_value(original)
        grid = card.locator("svg").bounding_box()
        x = grid["x"] + grid["width"] * 15.5 / 80
        y = grid["y"] + grid["height"] * 1.5 / 12
        page.mouse.click(x, y)
        expect(text).to_have_value(original)
        page.mouse.click(x, y, button="right")
        menu = page.get_by_role("dialog")
        menu.get_by_role("spinbutton").fill("2")
        menu.get_by_text("Aplicar").click()
        expect(menu.get_by_role("alert")).to_contain_text("referenciada")
        expect(text).to_have_value(original)
        page.keyboard.press("Escape")
        page.keyboard.press("ArrowUp")
        for _ in range(15):
            page.keyboard.press("ArrowLeft")
    edition.select_option("1972")
    original = "DO (1000) NEXT\nDO GIVE UP"
    text.fill(original)
    edition.select_option("1967")
    card.focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Shift+F10")
    menu.get_by_role("spinbutton").fill("1000")
    menu.get_by_text("Aplicar").click()
    expect(menu.get_by_role("alert")).to_contain_text("referencia existente")
    expect(text).to_have_value(original)
    menu.get_by_role("spinbutton").fill("17")
    menu.get_by_text("Aplicar").click()
    expect(text).to_have_value("DO (1000) NEXT\n(17) DO GIVE UP")


def check_structure(page, origin):
    page.goto(origin + "/intercal")
    text = page.locator("#source")
    original = "DO GIVE UP\n" * 10 + "DO (1000) NEXT\n(1000) PLEASE DO .1 <- #42\n"
    text.fill(original)
    page.locator("#edition").select_option("1967")
    edit = page.locator(".structure-tools button").first
    dialog = page.locator("dialog.structure")
    save = dialog.get_by_text("Confirmar")
    action = dialog.locator("select").nth(1)
    edit.click()
    dialog.locator("select").first.select_option("11")
    action.select_option("delete")
    expect(save).to_be_disabled()
    expect(dialog.locator("output")).to_contain_text("referenciada")
    action.select_option("before")
    nested = "DO :1 <- '.1$#2'~'.3$#4'"
    dialog.locator("input").fill(nested)
    expect(dialog.locator("output")).to_contain_text("15 filas")
    page.keyboard.press("Escape")
    assert text.input_value() == original
    edit.click()
    dialog.locator("select").first.select_option("11")
    action.select_option("before")
    dialog.locator("input").fill(nested)
    save.click()
    assert text.input_value() == original.replace("(1000) PLEASE", nested + "\n(1000) PLEASE")
    expect(page.locator(".punch")).to_have_count(2)
    expect(page.locator(".punch").first).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_text("Deshacer", exact=True).click()
    assert text.input_value() == original
    edit.click()
    dialog.locator("select").first.select_option("11")
    dialog.locator("input").fill("READ OUT #42")
    save.click()
    assert text.input_value() == original.replace(".1 <- #42", "READ OUT #42")
    edit.click()
    dialog.locator("select").first.select_option("0")
    action.select_option("delete")
    save.click()
    assert text.input_value().startswith("DO GIVE UP\n" * 9 + "DO (1000) NEXT")
    page.get_by_text("Romanos", exact=True).click()
    edit.click()
    dialog.locator("select").first.select_option("0")
    dialog.locator("input").fill(".1 <- #42")
    save.click()
    page.locator("#run").click()
    expect(page.locator("#state")).to_have_text("Completado", timeout=65000)
    expect(page.locator("#output")).to_have_text("XLII")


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
        workers = []
        resources = []
        page.on("worker", lambda worker: workers.append(worker.url))
        page.on("request", lambda request: resources.append(request.url.split("/")[-1]))
        page.goto(origin + "/intercal")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page).to_have_title("INTERCAL")
        expect(page.locator("h1")).to_have_text("INTERCAL")
        expect(page.locator("#edition")).to_have_value("1972")
        expect(page.locator("#cards")).to_be_hidden()
        page.locator("#edition").select_option("1967")
        expect(page.locator(".punch")).to_have_count(1)
        run = page.locator("#run")
        metrics = page.locator("#metrics")

        def execute(output, hit):
            run.click(timeout=15000)
            expect(page.locator("#state")).to_have_text("Completado", timeout=65000)
            expect(page.locator("#output")).to_have_text(output)
            expect(metrics).to_contain_text("Caché reutilizada" if hit else "Caché sin reutilizar")
            print(metrics.inner_text())

        for name, output in (
            ("Hola", "Hola!"),
            ("Romanos", "XIV"),
            ("Criba", "II III V VII XI"),
        ):
            page.get_by_role("button", name=name).click()
            execute(output, False)
            if name == "Hola":
                for _ in range(3):
                    execute(output, True)
        expect(page.locator(".punch")).to_have_count(2)
        program = page.locator("#source").input_value()
        page.locator("#edition").select_option("1972")
        expect(page.locator("#cards")).to_be_hidden()
        expect(page.locator("#source")).to_have_value(program)
        expect(page.locator("#output")).to_have_text("II III V VII XI")
        page.locator("#source").fill("DO WRITE IN .1\nPLEASE READ OUT .1\nDO GIVE UP\n")
        for number, expected, hit in (("ONE", "I", False), ("TWO", "II", True), ("ONE", "I", True)):
            page.locator("#stdin").fill(number + "\n")
            execute(expected, hit)
        page.get_by_role("button", name="Hola").click()
        execute("Hola!", False)  # Only the last source is retained.
        assert len(workers) == 1
        for asset in ("clang.wasm", "lld.wasm", "sysroot.tar", "libick.a"):
            assert resources.count(asset) == 1, (asset, resources)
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
        with page.expect_worker():
            run.click()
        page.locator("#stop").click()
        expect(page.locator("#state")).to_have_text("Detenido")
        expect(page.locator("#output")).to_be_empty()
        assert len(workers) == 2  # The failed compilation evicted its worker.
        with page.expect_download() as event:
            page.locator("#save").click()
        assert event.value.path().read_text() == page.locator("#source").input_value()
        page.clock.install()
        page.get_by_role("button", name="Hola").click()
        execute("Hola!", False)
        assert len(workers) == 3
        page.clock.fast_forward(121000)
        execute("Hola!", False)
        assert len(workers) == 4
        page.locator("#source").fill(
            "DO (1) NEXT\nPLEASE DO GIVE UP\n(1) DO FORGET #1\nDO (1) NEXT\n"
        )
        run.click()
        page.clock.fast_forward(61000)
        expect(page.locator("#state")).to_contain_text("Tiempo agotado")
        page.get_by_role("button", name="Romanos").click()
        execute("XIV", False)
        assert len(workers) == 5
        assert not blocked, blocked
        other = browser.new_page()
        other.goto(origin + "/intercal-67")
        picker = other.locator("#edition")
        expect(picker).to_have_value("1972")
        for year in ("1967", "1972"):
            picker.select_option("2027")
            expect(other.locator("h1")).to_have_text("Uranus")
            expect(picker).to_have_value("2027")
            picker.select_option(year)
            expect(other.locator("h1")).to_have_text("INTERCAL")
            expect(picker).to_have_value(year)
        other.wait_for_load_state("domcontentloaded")
        source = other.locator("#source")
        program = "DO GIVE UP\n" * 12 + "DO .1 <- #42\n"
        source.fill(program)
        picker.select_option("1967")
        expect(source).to_be_hidden()
        expect(other.locator(".punch")).to_have_count(2)
        first, second = other.locator(".punch").all()
        first.focus()
        for _ in range(61):
            other.keyboard.press("ArrowRight")
        other.keyboard.press("Tab")
        expect(second).to_be_focused()
        assert "columna 1 ·" in second.get_attribute("aria-label")
        other.keyboard.press("Space")
        assert source.input_value() == program.replace("DO .1", "(32768) DO .1")
        other.keyboard.press("Space")
        assert source.input_value() == program
        paper = second.locator("svg")
        paper.scroll_into_view_if_needed()
        box = paper.bounding_box()
        other.mouse.click(box["x"] + box["width"] * 61.5 / 80, box["y"] + box["height"] / 24)
        expect(second).to_be_focused()
        assert "columna 62 ·" in second.get_attribute("aria-label")
        assert source.input_value() == program.replace("#42", "#43")
        other.keyboard.press("Space")
        assert source.input_value() == program
        other.keyboard.press("ArrowLeft")
        other.keyboard.press("Shift+Tab")
        expect(first).to_be_focused()
        assert "columna 62 ·" in first.get_attribute("aria-label")
        second.focus()
        other.keyboard.press("Shift+F10")
        dialog = other.get_by_role("dialog")
        dialog.get_by_role("spinbutton").fill("65536")
        dialog.get_by_text("Aplicar").click()
        expect(dialog).to_be_visible()
        other.keyboard.press("Escape")
        expect(second).to_be_focused()
        assert source.input_value() == program
        other.mouse.click(
            box["x"] + box["width"] * 54.5 / 80, box["y"] + 1, button="right"
        )
        assert source.input_value() == program
        dialog.get_by_role("spinbutton").fill("123")
        dialog.get_by_text("Aplicar").click()
        program = program.replace("#42", "#123")
        assert source.input_value() == program
        expect(second).to_be_focused()
        other.once("dialog", lambda dialog: dialog.accept())
        picker.select_option("2027")
        expect(other.locator("h1")).to_have_text("Uranus")
        picker.select_option("1972")
        expect(source).to_have_value(program)
        assert other.url == origin + "/intercal"
        assert other.evaluate("sessionStorage.getItem('intercal.return-source.v1')") is None
        mobile = browser.new_page(has_touch=True, viewport={"width": 390, "height": 900})
        mobile.goto(origin + "/intercal")
        original = "DO :1 <- '.1$#2'~'.3$#4'\nPLEASE READ OUT :1\nDO GIVE UP\n"
        text = mobile.locator("#source")
        text.fill(original)
        mobile.locator("#edition").select_option("1967")
        expect(text).to_be_hidden()
        assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
        grid = mobile.locator(".punch svg").bounding_box()
        point = {
            "x": grid["x"] + grid["width"] * 42.5 / 80,
            "y": grid["y"] + grid["height"] * 2.5 / 12,
        }
        touch = mobile.context.new_cdp_session(mobile)
        touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]})
        menu = mobile.get_by_role("dialog")
        expect(menu).to_be_visible()
        touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        assert text.input_value() == original
        menu.locator("select").select_option("2")
        menu.get_by_text("Aplicar").click()
        assert text.input_value() == original.replace(".3$#4", ".3~#4")
        mobile.locator("#editText").click()
        expect(text).to_be_visible()
        text.fill("DO NOTE THIS")
        mobile.locator("#edition").select_option("1967")
        expect(text).to_be_visible()
        expect(text).to_have_value("DO NOTE THIS")
        expect(mobile.locator("#warning")).to_contain_text("Línea 1")
        check_reserved_hold(mobile, origin)
        check_label_guards(mobile, origin)
        check_structure(mobile, origin)
        browser.close()


if __name__ == "__main__":
    main()

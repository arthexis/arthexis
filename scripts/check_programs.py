"""Disposable Chromium context only. No live site or pre-existing user data."""
import json
import os
import re

from playwright.sync_api import expect, sync_playwright


def check(browser):
    origin = "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000")))
    context = browser.new_context(viewport={"width": 390, "height": 900}, has_touch=True)
    context.add_init_script("try { sessionStorage.setItem('intercal.r80-layout.v1','R80-F55/2') } catch {}")
    context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
    page = context.new_page()
    page.goto(origin + "/intercal")
    page.evaluate("""()=>{localStorage.setItem('unrelated','sentinel');
                     sessionStorage.setItem('another','untouched')}""")
    source, picker = page.locator("#source"), page.locator("#edition")
    files = page.locator("nav [data-file]")
    initial = ["Hola.i", "Romanos.i", "Criba.i"]
    expect(files).to_have_text(initial)
    sbom = page.evaluate("""async()=> (await fetch(
        document.querySelector('a[href$="sbom.cdx.json"]').href)).json()""")
    revs = {c["version"] for c in sbom["components"]
            if c["name"] in {"C-INTERCAL emitter", "C-INTERCAL libick and headers"}}
    assert len(revs) == 1
    emitter, = [c for c in sbom["components"] if c["name"] == "C-INTERCAL emitter"]
    version = re.search(r"fork of ([0-9.]+)\. ", emitter["description"])[1]
    labels = [f"{year} ({version})" for year in (1967, 1972, 2027)] + ["98472"]
    expect(picker.locator("option")).to_have_text(labels)
    for i in range(3):
        files.nth(i).click()
        source.fill(f"DO .1 <- #{42+i}\nDO GIVE UP")
    files.first.click()
    picker.select_option("1967")
    paper = page.locator(".punch svg")
    bounds = paper.bounding_box()
    page.touchscreen.tap(bounds["x"] + 61.5*bounds["width"]/80, bounds["y"]+bounds["height"]/24)
    assert source.input_value().startswith("DO .1 <- #43")
    picker.select_option("1972")
    page.locator("#newProgram").click()
    expect(source).to_have_value("")
    source.fill("DO GIVE UP")
    page.locator("#newProgram").click()
    expect(files).to_have_text(initial + ["Programa.i", "Programa 2.i"])
    source.fill("PLEASE DO GIVE UP")
    page.locator("#rename").click()
    name = page.locator("#naming input")
    for invalid in ("hola.I", "<img>", "../x", "dos.i.i"):
        name.fill(invalid)
        name.press("Enter")
        expect(page.locator("#naming [role=alert]")).not_to_be_empty()
    name.fill("Quinto.I")
    name.press("Enter")
    page.reload()
    expect(files).to_have_text(initial + ["Programa.i", "Quinto.i"])
    expect(page.locator("#filename")).to_have_text("Quinto.i")
    expect(source).to_have_value("PLEASE DO GIVE UP")
    picker.select_option("2027")
    expect(picker.locator("option")).to_have_text(labels)
    expect(page.locator(".tools b").last).to_have_text("Quinto.i")
    expect(page.locator("nav > div")).to_have_count(2)
    expect(page.locator(".tip,#restore,#save,#newProgram")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    for file, value in zip(initial, (43,43,44)):
        expect(page.get_by_role("textbox", name=file, exact=True)).to_have_value(f"DO .1 <- #{value}\nDO GIVE UP")
    page.get_by_role("textbox", name="Romanos.i", exact=True).fill("DO READ OUT #7\nDO GIVE UP")
    page.once("dialog", lambda d: d.accept("Siete.i"))
    page.get_by_role("region", name="Romanos.i").get_by_text("Renombrar").click()
    expect(page.get_by_role("textbox", name="Siete.i")).to_have_value("DO READ OUT #7\nDO GIVE UP")
    page.locator("#note").click()
    page.locator(".note textarea").last.fill("Nota que se conserva")
    page.locator("#code").click()
    page.get_by_role("textbox", name="Programa 2.i", exact=True).fill("DO .2 <- #9")
    picker.select_option("1972")
    expect(source).to_have_value("DO .2 <- #9")
    expect(files).to_have_text(["Hola.i", "Siete.i", "Criba.i", "Programa.i", "Quinto.i", "Programa 2.i"])
    files.nth(1).click()
    expect(source).to_have_value("DO READ OUT #7\nDO GIVE UP")
    files.first.click()
    picker.select_option("1967")
    page.locator(".punch").focus()
    for _ in range(20):
        page.keyboard.press("ArrowRight")
    page.keyboard.press("Space")
    expect(page.locator("#save")).to_contain_text(".r80")
    files.nth(2).click()
    assert "#44" in source.input_value()
    page.reload()
    files.first.click()
    expect(page.locator("#rawError")).to_be_visible()
    picker.select_option("2027")
    expect(page.get_by_role("textbox", name="Hola.i", exact=True)).to_have_value("")
    expect(page.locator("#all")).to_be_disabled()
    expect(page.locator(".note article").last).to_have_text("Nota que se conserva")
    sibling = context.new_page()
    sibling.goto(origin + "/intercal")
    expect(sibling.locator("#rawError")).to_be_visible()
    sibling.locator("nav [data-file]").nth(2).click()
    sibling.locator("#source").fill("DO GIVE UP")
    expect(page.get_by_role("textbox", name="Criba.i", exact=True)).to_have_value("DO GIVE UP")
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#erase").click()
    expect(page.locator(".program")).to_have_count(6)
    page.once("dialog", lambda d: d.accept())
    page.locator("#erase").click()
    expect(page.locator(".program")).to_have_count(3)
    expect(sibling.locator("nav [data-file]")).to_have_count(3)
    page.reload()
    expect(page.get_by_role("textbox", name="Hola.i", exact=True)).to_have_value(
        sibling.locator("#source").input_value())
    assert page.evaluate("localStorage.unrelated==='sentinel' && sessionStorage.another==='untouched'")
    sibling.evaluate("sessionStorage.setItem('intercal.return-source.v1','DO .7 <- #9')")
    sibling.reload()
    expect(sibling.locator("#source")).to_have_value("DO .7 <- #9")
    sibling.reload()
    expect(sibling.locator("nav [data-file]")).to_have_count(4)
    context.close()
    imports(browser, origin)


def imports(browser, origin):
    page = browser.new_page()
    page.add_init_script("try { sessionStorage.setItem('intercal.r80-layout.v1','R80-F55/2') } catch {}")
    page.goto(origin + "/uranus")
    picker = page.locator("#edition")
    programs = page.locator(".program")
    note = {"cell_type": "markdown", "source": "# Cuaderno de prueba"}
    code = {"cell_type": "code", "source": "DO .1 <- #42"}
    native = {"format": "uranus", "version": 1, "cells": [note]}
    legacy = {"nbformat": 4, "metadata": {"language_info": {"name": "INTERCAL"}}, "cells": [note, code]}

    def open_book(book, ext="uranus", accept=True):
        expect(page.locator("#engine")).to_contain_text("disponible")
        if accept is not None:
            page.once("dialog", lambda d: d.accept() if accept else d.dismiss())
        page.locator("#file").set_input_files({
            "name": "test." + ext, "mimeType": "application/json", "buffer": json.dumps(book).encode()})
        if accept:
            expect(page.locator("#message")).to_contain_text("Cuaderno abierto")

    def export():
        expect(page.locator("#engine")).to_contain_text("disponible")
        with page.expect_download() as event:
            page.locator("#export").click()
        assert event.value.suggested_filename == "cuaderno.uranus"
        return json.loads(event.value.path().read_bytes())

    page.evaluate("window.ask=window.confirm; window.confirm=()=>{window.cancelled=true;return false}")
    open_book(native, accept=None)
    page.wait_for_function("window.cancelled")
    expect(programs).to_have_count(3)
    page.evaluate("window.confirm=window.ask")
    open_book({**native, "version": 100}, accept=None)
    expect(page.locator("#message")).to_contain_text("No se abrió")
    expect(programs).to_have_count(3)
    open_book(native)
    expect(programs).to_have_count(0)
    picker.select_option("1972")
    expect(page.locator("nav [data-file]")).to_have_count(0)
    expect(page.locator("#run")).to_be_disabled()
    picker.select_option("2027")
    for ext in ("painb", "ipynb"):
        open_book(legacy, ext)
        expect(programs).to_have_count(1)
        expect(programs.locator("pre")).to_be_empty()
        page.reload()
        expect(programs).to_have_count(1)
    open_book({**native, "cells": [note, {**code, "name": "Uno.i"}, code]})
    expect(programs).to_have_count(2)
    page.once("dialog", lambda d: d.accept("Dos"))
    programs.last.get_by_text("Renombrar").click()
    picker.select_option("1972")
    expect(page.locator("nav [data-file]")).to_have_text(["Uno.i", "Dos.i"])
    page.locator("#source").fill("DO .1 <- #17")
    picker.select_option("1967")
    page.locator(".punch").focus()
    for _ in range(20):
        page.keyboard.press("ArrowRight")
    page.keyboard.press("Space")
    picker.select_option("2027")
    book = export()
    assert book["cells"][0] == {**note, "metadata": {}}
    assert book["cells"][2]["name"] == "Dos.i" and book["cells"][2]["r80"]["rows"]
    open_book(book)
    expect(programs).to_have_count(2)
    assert export() == book
    page.close()


if __name__ == "__main__":
    with sync_playwright() as runner:
        chromium = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        check(chromium)
        chromium.close()

"""Exercise real Uranus cells against a mounted loopback pair."""

import json
import os

from playwright.sync_api import expect, sync_playwright


def portable_limits(page):
    limit = 4 * 1024 * 1024
    downloads = []
    page.on("download", lambda item: downloads.append(item))

    def export():
        with page.expect_download() as event:
            page.locator("#export").click()
        return event.value.path()

    # Synthetic stream output must not prevent a portable source-only copy.
    page.locator("pre").first.evaluate("(el, n) => { el.textContent = 'x'.repeat(n); }", limit)
    small = export()
    assert not any(cell.get("outputs") for cell in json.loads(small.read_bytes())["cells"])
    assert page.locator("pre").first.evaluate("el => el.textContent.length") == limit
    page.locator("#file").set_input_files(small)
    expect(page.locator("pre").first).to_be_empty()
    page.evaluate("""() => {
        while (document.querySelectorAll('section').length < 65)
            document.querySelector('#note').click();
        for (const el of document.querySelectorAll('section > textarea')) el.value = '';
    }""")
    padding = limit - 1 - export().stat().st_size
    page.evaluate("""n => {
        for (const el of document.querySelectorAll('section > textarea')) {
            const size = Math.min(n, 65536);
            el.value = '界'.repeat(Math.floor(size / 3)) + 'a'.repeat(size % 3);
            n -= size;
        }
    }""", padding)
    accepted = export()
    assert accepted.stat().st_size == limit - 1
    page.locator("#save").click()
    expect(page.locator("#message")).to_contain_text("Guardado")
    page.evaluate("window.savedCopy = sessionStorage.getItem('uranus.v1')")
    last = page.locator("section > textarea").last
    last.evaluate("el => el.value += 'é'")
    original = last.input_value()
    page.locator("#export").click()
    expect(page.locator("#message")).to_contain_text("No se exportó")
    page.locator("#save").click()
    expect(page.locator("#message")).to_contain_text("No se pudo guardar")
    page.locator("#file").set_input_files(
        {"name": "over.ipynb", "mimeType": "application/json", "buffer": accepted.read_bytes() + b"  "}
    )
    expect(page.locator("#message")).to_contain_text("No se abrió")
    assert last.input_value() == original and len(downloads) == 3
    assert page.evaluate("savedCopy === sessionStorage.getItem('uranus.v1')")
    page.locator("#file").set_input_files(accepted)
    expect(page.locator("#message")).to_contain_text("Cuaderno abierto")
    assert last.input_value() == original[:-1]
    assert export().read_bytes() == accepted.read_bytes()


def session_contract(page):
    workers, requests = [], []
    page.on("worker", lambda worker: workers.append(worker.url))
    page.on("request", lambda req: requests.append(req.url.split("/")[-1]))
    page.reload()
    programs = page.locator(".program")
    first, second = programs.nth(0), programs.nth(1)

    def execute(cell, output, hit):
        cell.locator(".run").click()
        expect(cell.locator("[role=status]")).to_contain_text("Completado", timeout=65000)
        expect(cell.locator("pre")).to_have_text(output)
        expect(cell.locator("small")).to_contain_text("Caché reutilizada" if hit else "Sin reutilizar")

    execute(second, "Hola!", False)
    execute(second, "Hola!", True)
    source = "DO WRITE IN .1\nPLEASE READ OUT .1\nDO GIVE UP\n"
    for cell, number in ((first, "ONE"), (second, "TWO")):
        cell.locator("textarea").first.fill(source)
        cell.locator("summary").click()
        cell.locator("textarea").last.fill(number + "\n")
    execute(first, "I", False)
    execute(second, "II", True)
    expect(first.locator("pre")).to_have_text("I")
    second.locator("textarea").last.fill("THREE\n")
    expect(second.locator("small")).to_be_empty()
    execute(second, "III", True)
    for _ in range(2):
        second.get_by_role("button", name="Subir celda").click()
    expect(first.locator("pre")).to_have_text("III")
    expect(second.locator("pre")).to_have_text("I")
    execute(second, "I", True)
    assert len(workers) == 1 and workers[0].endswith("/site/session.mjs")
    for asset in ("clang.wasm", "lld.wasm", "sysroot.tar", "libick.a"):
        assert requests.count(asset) == 1, (asset, requests)

    second.locator("textarea").first.fill(
        "DO (4999) NEXT\nPLEASE DO GIVE UP\nDO GIVE UP\nDO GIVE UP\n"
    )
    page.locator("#all").click()
    expect(page.locator("#progress")).to_contain_text("1 de 3 completadas · Error de compilación", timeout=65000)
    expect(first.locator("pre")).to_have_text("III")
    expect(programs.last.locator("pre")).to_be_empty()
    loop = "DO (1) NEXT\nPLEASE DO GIVE UP\n(1) DO FORGET #1\nDO (1) NEXT\n"
    first.locator("textarea").first.fill(loop)
    with page.expect_worker():
        page.locator("#all").click()
    page.locator("#halt").click()
    expect(page.locator("#progress")).to_contain_text("0 de 3 completadas · Detenido")
    expect(second.locator("pre")).to_be_empty()
    page.clock.install()
    second.locator("textarea").first.fill(source)
    execute(second, "I", False)
    expect(first.locator("pre")).to_be_empty()
    page.clock.fast_forward(121000)
    execute(second, "I", False)
    first.locator(".run").click()
    page.clock.fast_forward(61000)
    expect(first.locator("[role=status]")).to_contain_text("Tiempo agotado")
    execute(second, "I", False)
    expect(first.locator("pre")).to_be_empty()
    assert len(workers) == 5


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
        page.locator("#all").click()
        for i, expected in enumerate(("XIV", "Hola!", "II III V VII XI")):
            cell = programs.nth(i)
            expect(cell.locator("pre")).to_have_text(expected, timeout=65000)
            expect(cell.locator("[role=status]")).to_contain_text("Completado")
        first = programs.first
        undo = page.locator("#undo")
        expect(undo).to_be_hidden()
        page.once("dialog", lambda dialog: dialog.accept())
        first.get_by_role("button", name="Eliminar celda").click()
        expect(programs).to_have_count(2)
        undo.click()
        expect(undo).to_be_hidden()
        expect(first.locator("pre")).to_have_text("XIV")
        expect(first.locator("[role=status]")).to_have_text("[1] Completado")
        expect(first.locator("textarea").first).to_be_focused()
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
        note.get_by_role("button", name="Subir celda", exact=False).click()
        page.once("dialog", lambda dialog: dialog.accept())
        note.get_by_role("button", name="Eliminar celda").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        undo.click()
        page.locator("#save").click()
        expect(page.locator("#message")).to_contain_text("Guardado")
        page.reload()
        page.on("dialog", lambda dialog: dialog.accept())
        page.locator("#restore").click()
        expect(page.locator("section").nth(-2).locator("strong")).to_have_text("Mundo")
        expect(first.locator("pre")).to_be_empty()
        page.locator(".note").last.get_by_role("button", name="Eliminar celda").click()
        page.locator("#file").set_input_files(event.value.path())
        expect(undo).to_be_hidden()
        expect(programs).to_have_count(3)
        expect(first.locator("pre")).to_be_empty()
        page.locator("#file").set_input_files(
            {"name": "bad.ipynb", "mimeType": "application/json", "buffer": b"{}"}
        )
        expect(page.locator("#message")).to_contain_text("No se abrió")
        expect(programs).to_have_count(3)
        first.locator("textarea").first.fill("")
        page.locator("#all").click()
        expect(page.locator("#progress")).to_contain_text("0 de 3")
        expect(programs.nth(1).locator("[role=status]")).to_have_text("Sin ejecutar")
        portable_limits(page)
        session_contract(page)
        assert not blocked, blocked
        browser.close()


if __name__ == "__main__":
    main()

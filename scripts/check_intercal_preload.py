"""Loopback-only preloading and retry checks with the verified pair installed."""
import os

from playwright.sync_api import expect, sync_playwright


def check(browser, origin):
    page = browser.new_page()
    page.add_init_script("""window.messages=[];
        const Original=window.Worker;
        window.Worker=class extends Original {
          postMessage(data,...rest) {
            messages.push(Object.keys(data).sort().join(','));
            return super.postMessage(data,...rest);
          }
        };""")
    # Fail only the first background start. A click can still start a real worker.
    page.route("**/site/ick.wasm", lambda route: route.abort(), times=1)
    page.goto(origin + "/intercal")
    expect(page.locator("#state")).to_contain_text("reintentar", timeout=15000)
    assert page.evaluate("messages") == ["mode"]
    expect(page.locator("#output")).to_be_empty()
    page.get_by_role("button", name="Romanos").click()
    page.locator("#run").click()
    expect(page.locator("#output")).to_have_text("XIV", timeout=65000)
    page.close()

    for path in ("/intercal-67?edition=1967", "/uranus"):
        page = browser.new_page()
        dispatched = []
        page.on("request", lambda request: dispatched.append(request.url.split("/")[-1]))
        page.goto(origin + path)
        if "clang.wasm" not in dispatched:
            page.wait_for_event("requestfinished", predicate=lambda request: request.url.endswith("clang.wasm"),
                                timeout=20000)
        expect(page.locator("#engine,#state")).not_to_contain_text("Preparando", timeout=20000)
        assert len(page.workers) == 1
        assert not any(page.locator("pre").all_text_contents())
        if path.startswith("/intercal"):
            page.locator("#edition").select_option("1972")
            page.get_by_role("button", name="Romanos").click()
            page.locator("#run").click()
            output = page.locator("#output")
        else:
            page.locator(".program .run").first.click()
            output = page.locator(".program pre").first
        expect(output).to_have_text("XIV", timeout=65000)
        for name in ("ick.wasm", "clang.wasm", "lld.wasm", "sysroot.tar"):
            assert dispatched.count(name) == 1, (name, dispatched)
        page.close()


if __name__ == "__main__":
    with sync_playwright() as runner:
        session = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        check(session, "http://127.0.0.1:" + str(int(os.getenv("INTERCAL_PORT", "8000"))))
        session.close()

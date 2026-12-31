"""Compare loopback editors. No request interception or preloaded browser cache."""
import json
import os
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def measure(page, pause):
    expect(page.locator("#run")).to_be_enabled()
    page.get_by_role("button", name="Romanos").click()
    page.wait_for_timeout(pause)
    assert not page.locator("#output").inner_text()
    assert not page.evaluate("window.jobs.length")
    timing = page.evaluate("""async()=>{
        const click = performance.now();
        document.querySelector('#run').click();
        await new Promise(resolve=>{
            const state = document.querySelector('#state');
            const watch = new MutationObserver(()=>{
                if (!document.querySelector('#run').disabled) {watch.disconnect();resolve();}
            });
            watch.observe(state,{childList:true});
        });
        const end=performance.now();
        return {click,end,wait:end-click,origin:performance.timeOrigin,
            paint:performance.getEntriesByName('first-contentful-paint')[0]?.startTime,
            ...window.jobs[0]};
    }""")
    assert page.locator("#output").inner_text().strip() == "XIV", timing
    assert len(page.workers) == 1
    detail = page.workers[0].evaluate("""()=>({
        origin:performance.timeOrigin,
        assets:performance.getEntriesByType('resource').map(r=>[
            r.name.split('/').pop(),r.startTime,r.responseEnd,r.transferSize,r.decodedBodySize]),
        stages:Object.fromEntries(performance.getEntriesByType('mark').map(m=>[m.name,m.startTime]))
    })""")
    warm = []
    for _ in range(3):
        page.evaluate("document.getElementById('run').click()")
        expect(page.locator("#run")).to_be_enabled()
        assert page.locator("#output").inner_text().strip() == "XIV"
        warm.append(page.evaluate("window.jobs.at(-1)"))
    assert all(j["hit"] for j in warm)
    return dict(timing=timing, worker=detail, warm=warm)


def main():
    ports = [int(port) for port in sys.argv[1:]]
    with sync_playwright() as runner:
        for repeat in range(int(os.getenv("REPEATS", "3"))):
            for mobile in (False, True):
                for pause in (0, 2500):
                    for port in (ports if repeat % 2 == 0 else ports[::-1]):
                        options = dict(viewport={"width": 390 if mobile else 1366, "height": 900},
                                       is_mobile=mobile, has_touch=mobile)
                        profile = TemporaryDirectory()
                        if os.getenv("DISK_PROFILE"):
                            context = runner.chromium.launch_persistent_context(
                                profile.name, executable_path=os.getenv("CHROMIUM"), **options)
                            browser = context.browser
                        else:
                            browser = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                            context = browser.new_context(**options)
                        page = context.new_page()
                        page.add_init_script("""window.jobs=[];
                            window.Worker=class extends Worker {
                              constructor(...args){
                                super(...args);
                                this.addEventListener('message',({data})=>{
                                  const r=data.result;
                                  if (!r) return;
                                  jobs.push({load:r.load_ms,compile:r.compile.elapsed_ms-(r.load_ms||0),
                                    run:r.run?.elapsed_ms,hit:r.artifact_cache_hit,
                                    roundtrip:performance.now()-this.sent});
                                });
                              }
                              postMessage(data,...rest){
                                this.sent=performance.now();
                                return super.postMessage(data,...rest);
                              }
                            }""")
                        page.goto(f"http://127.0.0.1:{port}/intercal")
                        cold = measure(page,pause)
                        page.reload()
                        reload = measure(page,0)
                        print(json.dumps(dict(port=port, mobile=mobile, pause=pause,
                                              version=browser.version, repeat=repeat,
                                              cold=cold, reload=reload)), flush=True)
                        context.close()
                        browser.close()
                        profile.cleanup()


if __name__ == "__main__":
    main()

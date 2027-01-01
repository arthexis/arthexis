"""Offline reader smoke test. Needs Playwright, Chromium, Pillow and zxing-cpp locally."""
import io
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import zxingcpp
from PIL import Image
from playwright.sync_api import sync_playwright


def check(page, suffix, previous):
    page.evaluate("document.fonts.ready")
    target = "https://arthexis.com/1967/" + suffix
    assert page.locator("#desk .prices p a").count() == 4
    assert page.locator("#share").get_attribute("href") == target
    assert page.locator("#qr-link").get_attribute("href") == target
    assert page.locator("#back article").count() == previous
    assert page.locator("footer svg").count() == 1
    assert page.locator("#print-date").get_attribute("datetime") == "1967-" + suffix[:5].replace("/", "-")
    image = Image.open(io.BytesIO(page.locator("#qr-link").screenshot())).convert("RGB")
    codes = zxingcpp.read_barcodes(image)
    assert [code.text for code in codes] == [target]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check_desk(page):
    counts = page.evaluate("""()=>{
      const root=document.querySelector('#desk'), counts={};
      for (const [key,row] of Object.entries(deskData.calendar)) {
        renderDesk(key);
        const n=root.childElementCount;
        counts[n]=(counts[n]||0)+1;
        const side=root.querySelector('.daily-side');
        const feasts=[...root.querySelectorAll('h2')].filter(h=>h.textContent==='Santoral');
        if (feasts.length!==Number(!!row.feast) || root.querySelectorAll('.advert').length!==Number(!!row.ad)
          || (row.feast && (side.firstElementChild!==feasts[0].parentNode ||
            !side.firstElementChild.textContent.includes(row.feast.summary)))
          || (row.ad && side.lastElementChild!==root.querySelector('.advert'))
          || root.querySelectorAll('.prices p').length!==4) throw Error(key);
      }
      const key=Object.keys(deskData.calendar).find(k=>deskData.calendar[k].feast);
      const row=deskData.calendar[key], ad=row.ad;
      delete row.ad;
      renderDesk(key);
      if (root.querySelector('.advert') || !root.querySelector('.daily-side h3')) throw Error(key);
      row.ad=ad;
      renderDesk(key);
      return counts;
    }""")
    assert counts == {"6": 365}
    for media in ("screen", "print"):
        page.emulate_media(media=media)
        feast = page.locator(".daily-side h3").first.bounding_box()
        ad = page.locator(".daily-side .advert").bounding_box()
        assert feast["y"] + feast["height"] < ad["y"] and abs(feast["x"] - ad["x"]) < 2
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.emulate_media(media="screen")
    page.evaluate("renderDesk('12-29')")


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")
    import django
    django.setup()
    from django.test import Client, override_settings

    with override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"]):
        html = Client().get("/1967/12/29").content

    # Synthetic reviewed copy only in this offline fixture. Never write the archive.
    _, rest = html.split(b'<script id="edition" type="application/json">', 1)
    raw, _ = rest.split(b'</script>', 1)
    data = json.loads(raw)
    for item, code in zip(data["days"]["12-29"], ("daga", "copa")):
        item["polarity"] = code
    fixture = html.replace(raw, json.dumps(data).replace("<", r"\u003c").encode(), 1)

    def local(route):
        url = urlsplit(route.request.url)
        if url.hostname == "arthexis.com" and url.path.startswith("/1967/fonts/"):
            route.fulfill(path=str(root / "arthexis/annual_fonts" / Path(url.path).name),
                          content_type="font/woff2")
        elif url.hostname == "arthexis.com" and route.request.is_navigation_request():
            route.fulfill(body=fixture if "marked" in url.query else html, content_type="text/html; charset=utf-8")
        else:
            route.abort()

    with TemporaryDirectory() as directory, sync_playwright() as runner:
        file = Path(directory) / "edition.html"
        file.write_bytes(html)
        browser = runner.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        for width in (390, 1366):
            page = browser.new_page(viewport={"width": width, "height": 900}, has_touch=width == 390)
            page.route("https://**/*", local)
            page.goto("https://arthexis.com/1967/12/29?drift=0&token=example#private")
            check(page, "12/29?drift=0", 2)
            check_desk(page)
            page.locator("#next").click()
            check(page, "12/30?drift=0", 2)
            page.go_back()
            check(page, "12/29?drift=0", 2)
            page.goto("https://arthexis.com/1967/01/01?drift=unknown&campaign=example")
            check(page, "01/01", 0)
            page.locator("#day").select_option("02")
            check(page, "01/02", 1)
            page.locator("footer summary").first.click()
            page.locator("footer summary").last.click()
            check(page, "01/02", 1)
            page.goto(file.as_uri() + "#fecha=02-28")
            check(page, "02/28", 2)
            page.locator("#next").click()
            check(page, "03/01", 2)
            page.goto("https://arthexis.com/1967/12/29?drift=0&marked")
            marks = page.locator("#lead .polarity")
            assert sorted(marks.all_text_contents()) == ["♠", "♥"]
            assert marks.filter(has_text="♠").get_attribute("aria-label") == "Polaridad editorial · Daga"
            articles = page.locator("#lead article")
            def visible():
                return marks.evaluate_all("nodes=>nodes.map(n=>Number(getComputedStyle(n).opacity)>0)")
            assert visible() == [False, False]
            if width == 390:
                articles.first.locator("h2").tap()
                assert visible() == [True, False]
                articles.nth(1).locator("h2").tap()
            else:
                articles.first.locator("h2").hover()
                assert visible() == [True, False]
                articles.nth(1).locator("h2").hover()
            assert visible() == [False, True]
            page.mouse.move(0, 0)
            articles.first.focus()
            page.keyboard.press("Tab")
            page.keyboard.press("Shift+Tab")
            assert visible() == [True, False]
            page.emulate_media(media="print")
            assert marks.first.is_hidden()
            page.close()
        browser.close()


if __name__ == "__main__":
    main()

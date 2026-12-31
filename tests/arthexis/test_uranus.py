from django.test import override_settings
from django.urls import reverse

from arthexis.intercal import REVISION


@override_settings(PUBLIC_WEB=False, ALLOWED_HOSTS=["testserver"])
def test_uranus_is_a_separate_local_notebook(client):
    assert reverse("uranus") == "/uranus"
    page = client.get("/uranus")
    assert page.status_code == 200
    assert b"Uranus" in page.content
    assert b"site/session.mjs" in page.content
    assert b"Uranus" not in client.get("/intercal").content
    assert b"Donald R. Woods" in page.content
    assert REVISION.encode() in page.content
    assert (
        page["Content-Security-Policy"]
        == client.get("/intercal")["Content-Security-Policy"]
    )
    assert client.post("/uranus").status_code == 405
    assert client.get("/uranus/ui/uranus.css")["Content-Type"] == "text/css"
    code = client.get("/uranus/ui/uranus.js")
    assert code.status_code == 200
    assert b'from "/intercal/ui/runtime.js"' in code.content
    assert b'from "/intercal/ui/session.js"' in code.content
    assert client.get("/uranus/ui/runtime.js").status_code == 404
    assert client.get("/intercal/ui/uranus.js").status_code == 404

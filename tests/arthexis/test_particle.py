"""Public route and byte-level contract for the approved instrument."""

import base64
import hashlib

import pytest
from django.test import override_settings
from django.urls import reverse


@pytest.mark.parametrize("public", [True, False])
@override_settings(ALLOWED_HOSTS=["testserver"])
def test_particle_v2(client, settings, public):
    settings.PUBLIC_WEB = public
    url = reverse("particle")
    assert url == "/particle"
    page = client.get(url)
    assert page.status_code == 200
    assert page["Content-Type"].startswith("text/html")
    assert hashlib.sha256(page.content).hexdigest() == (
        "fbbd96dd41c1967002f239f74128d07c4f0d60918cfa03cc304c8a7e22534b18"
    )
    script = page.content.split(b"<script>")[1].split(b"</script>")[0]
    digest = base64.b64encode(hashlib.sha256(script).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in page["Content-Security-Policy"]
    assert client.head(url).status_code == 200
    assert client.post(url).status_code == 405

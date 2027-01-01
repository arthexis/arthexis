"""Check the rendered reader and Atlas without contacting publishers in CI."""

import shutil
import subprocess
from pathlib import Path

import pytest
from django.template.loader import render_to_string


@pytest.mark.django_db
def test_public_document_links(client, settings):
    settings.PUBLIC_WEB = True
    script = render_to_string("base/annual/document-links.html")
    for route in ("/1967/12/26", "/1967/atlas", "/1967/12/26/atlas"):
        page = client.get(route)
        assert page.status_code == 200
        content = page.content.decode()
        assert script in content and " download=" not in content
        if route.endswith("atlas"):
            assert "article a[href]" in content
        else:
            assert "Gustavo Arias Murueta" in content and "footer a[href]" in content
            assert "documentLink(node)" in content
    node = shutil.which("node")
    if not node:
        pytest.skip("Node required to test the presentation of documentary references")
    checks = Path(__file__).with_name("document_links.cjs").read_text()
    subprocess.run([node, "-"], input=script + "\n" + checks, text=True, check=True, timeout=15)

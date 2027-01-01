"""Exercise the actual rendered handoff script, including clipboard failure."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from django.template.loader import render_to_string


def test_handoff_controls_do_not_require_application_static_hosting():
    # The prompt is data, never inserted into JavaScript or another URL.
    prompt = "</textarea><script>untrusted()</script> & review"
    page = render_to_string("demand/drive_controls.html", {"prompt": prompt})
    assert "&lt;/textarea&gt;&lt;script&gt;untrusted()&lt;/script&gt; &amp; review" in page
    assert 'id="drive-launch" href="https://chatgpt.com/" target="_blank" rel="noopener noreferrer"' in page
    assert 'id="drive-copy" disabled' in page
    assert 'id="drive-open" href="https://chatgpt.com/"' in page
    assert "Select and copy the prompt manually" in page or "select and copy the prompt manually" in page
    assert "<script src=" not in page


def test_rendered_handoff_script_handles_clipboard_and_native_link():
    node = shutil.which("node")
    if not node:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("Hosted CI must exercise handoff JavaScript with Node.")
        pytest.skip("Node is not installed in this local test environment.")
    page = render_to_string("demand/drive_controls.html", {"prompt": "Exact fixture"})
    script, = re.findall(r"<script>(.*?)</script>", page, flags=re.S)
    result = subprocess.run(
        [node, str(Path(__file__).with_name("drive_controls.cjs"))],
        input=script, text=True, capture_output=True, timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr

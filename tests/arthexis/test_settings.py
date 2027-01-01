import os
import subprocess
import sys

from django.conf import settings

def test_default_allowed_host_is_zero_address() -> None:
    env = os.environ.copy()
    env.pop("ARTHEXIS_ALLOWED_HOSTS", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import arthexis.settings as s; print(','.join(s.ALLOWED_HOSTS))",
        ],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.stdout.strip() == "0.0.0.0"


def test_allowed_hosts_are_read_from_comma_separated_environment() -> None:
    env = os.environ.copy()
    env["ARTHEXIS_ALLOWED_HOSTS"] = "0.0.0.0, arthexis.com"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import arthexis.settings as s; print(','.join(s.ALLOWED_HOSTS))",
        ],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.stdout.strip() == "0.0.0.0,arthexis.com"


def test_presentation_only():
    assert {a for a in settings.INSTALLED_APPS if a.startswith("apps.")} == {
        "apps.annual", "apps.base", "apps.governance"}
    assert not hasattr(settings, "CELERY_BEAT_SCHEDULE")
    assert not hasattr(settings, "CHANNEL_LAYERS")

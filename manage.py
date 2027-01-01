#!/usr/bin/env python3
"""Django management entrypoint for the Arthexis 4.0."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")

    if len(sys.argv) > 1 and sys.argv[1] not in {"check", "collectstatic", "makemigrations", "test"}:
        from arthexis.database import require_current
        from arthexis.settings import DATABASE_PATH
        require_current(DATABASE_PATH)

    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()

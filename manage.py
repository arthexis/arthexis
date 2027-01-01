#!/usr/bin/env python3
"""Django management entrypoint for the Arthexis 2.0 foundation."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")

    if sys.argv[1:2] in (["migrate"], ["seed"]):
        from arthexis.database import require_current
        from arthexis.settings import DATABASE_PATH
        require_current(DATABASE_PATH)

    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()

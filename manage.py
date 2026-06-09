"""Deprecated entry point.

The monolithic script was refactored into a package (config.py + hiddify/*)
with a CLI in main.py. This shim forwards to it so existing habits/cron jobs
keep working.

    python manage.py            ->  python main.py
"""
from main import main

if __name__ == "__main__":
    raise SystemExit(main())

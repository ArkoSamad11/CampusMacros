"""Import dining and nutrition data into the app's SQLite database."""

import os
import sys
from pathlib import Path
from time import sleep

import requests
from flask import Flask

from db import db
from dining import sync_menus
from nutrition import enrich_nutrition


def main():
    usage = "Usage: python sync_data.py menus [--watch MINUTES] | nutrition [limit] [--retry-unmatched]"
    if len(sys.argv) < 2 or sys.argv[1] not in ("menus", "nutrition"):
        raise SystemExit(usage)
    command = sys.argv[1]
    arguments = sys.argv[2:]
    interval = None
    if command == "menus" and arguments:
        if len(arguments) != 2 or arguments[0] != "--watch":
            raise SystemExit(usage)
        try:
            interval = int(arguments[1])
        except ValueError:
            raise SystemExit(usage) from None
        if not 1 <= interval <= 60:
            raise SystemExit("Use a refresh interval between 1 and 60 minutes.")

    if command == "nutrition":
        retry_unmatched = "--retry-unmatched" in arguments
        if retry_unmatched:
            arguments.remove("--retry-unmatched")
        if len(arguments) > 1:
            raise SystemExit(usage)
        key = os.environ.get("USDA_API_KEY")
        if not key:
            raise SystemExit("Set USDA_API_KEY to look up nutrition.")
        limit = 25
        if arguments:
            try:
                limit = int(arguments[0])
            except ValueError:
                raise SystemExit("Use a limit between 1 and 500.") from None
        if not 1 <= limit <= 500:
            raise SystemExit("Use a limit between 1 and 500.") from None

    instance = Path(os.environ.get("CAMPUSMACROS_INSTANCE_PATH") or Path(__file__).resolve().parent / "instance")
    app = Flask(__name__, instance_path=str(instance.resolve()))
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///campusmacros.db"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    with app.app_context():
        db.create_all()
    if command == "menus":
        refresh_menus(app, interval)
    else:
        with app.app_context():
            try:
                result = enrich_nutrition(key, limit, retry_unmatched=retry_unmatched)
                print(f"Checked {result['checked']} dishes and matched {result['matched']}.")
            except (requests.RequestException, ValueError, KeyError, TypeError):
                db.session.rollback()
                raise SystemExit("Nutrition sync failed. Previously saved data was retained.") from None


def refresh_menus(app, interval):
    while True:
        with app.app_context():
            try:
                result = sync_menus()
                print(f"Imported {result['halls']} dining halls and {result['services']} meal services.", flush=True)
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
                if interval is None:
                    raise SystemExit("Menu sync failed. Previously saved data was retained.") from None
                print("Menu sync failed. Previously saved data was retained.", file=sys.stderr, flush=True)
        if interval is None:
            return
        sleep(interval * 60)


if __name__ == "__main__":
    main()

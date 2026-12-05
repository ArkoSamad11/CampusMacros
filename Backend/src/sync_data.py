# the background job that keeps menus up to date, which docker-compose.yml runs every 15 minutes

import sys

import gemini
import requests

from app import app
from db import Food, Menu, MenuItem, db
from eatery import sync_menus
from nutrition import clear_prediction_failures, predict_missing_nutrition
from utils import today

USAGE = """Run from Backend/src:
    python sync_data.py menus            download today's and upcoming menus from Eatery"""


def update_menus():
    # downloads menus from Eatery, or keeps the old menus if the download fails
    try:
        hall_count, meal_count = sync_menus()
    except (requests.RequestException, ValueError, KeyError) as error:
        db.session.rollback()
        sys.exit(f"Menu sync failed, so the old menus were kept: {error}")
    print(f"Saved {meal_count} meals from {hall_count} dining halls.")
    clear_prediction_failures()
    missing = (
        Food.query.join(MenuItem).join(Menu)
        .filter(Food.calories.is_(None), Menu.date >= today())
        .distinct()
        .all()
    )
    try:
        predict_missing_nutrition(missing)
    except gemini.GeminiError as error:
        print(f"Nutrition estimates were not finished: {error}")


def main():
    # runs the command given on the command line
    command = sys.argv[1] if len(sys.argv) > 1 else None
    with app.app_context():
        if command == "menus":
            update_menus()
        else:
            sys.exit(USAGE)


if __name__ == "__main__":
    main()

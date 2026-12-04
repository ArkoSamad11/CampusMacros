# background jobs that keep the database up to date, which docker-compose.yml runs every 15 minutes

import sys

import requests
from sqlalchemy import func

import gemini
from app import app
from db import Food, Menu, MenuItem, db
from eatery import sync_menus
from nutrition import add_nutrition
from utils import today

USAGE = """Run from Backend/src:
    python sync_data.py menus            download today's and upcoming menus from Eatery
    python sync_data.py nutrition 40     look up nutrition for up to 40 foods on upcoming menus"""


def update_menus():
    # downloads menus from Eatery, or keeps the old menus if the download fails
    try:
        hall_count, meal_count = sync_menus()
    except (requests.RequestException, ValueError, KeyError) as error:
        db.session.rollback()
        sys.exit(f"Menu sync failed, so the old menus were kept: {error}")
    print(f"Saved {meal_count} meals from {hall_count} dining halls.")


def update_nutrition(limit):
    # looks up nutrition for foods on upcoming menus that haven't been searched yet
    # foods are picked in random order so ones still waiting on the web search don't block the rest
    # if the web search fails, the rest of the run uses USDA only instead of stopping
    upcoming = (
        db.session.query(Food.id).join(MenuItem).join(Menu)
        .filter(Food.checked.is_(False), Menu.date >= today())
        .distinct()
    )
    foods = Food.query.filter(Food.id.in_(upcoming)).order_by(func.random()).limit(limit).all()

    use_web = True
    found = 0
    for food in foods:
        try:
            checked = add_nutrition(food, use_web)
        except gemini.GeminiError as error:
            db.session.rollback()
            print(f"Web search unavailable, so the rest of this run uses USDA only: {error}")
            use_web = False
            checked = False
        if food.calories is not None:
            found += 1
        print(f"{food.name}: {food.source or ('not found' if checked else 'retry later')}")
    print(f"Checked {len(foods)} foods and found nutrition for {found}.")


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else None
    with app.app_context():
        if command == "menus":
            update_menus()
        elif command == "nutrition":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 25
            update_nutrition(limit)
        else:
            sys.exit(USAGE)


if __name__ == "__main__":
    main()

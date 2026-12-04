# downloads Cornell dining hall menus from AppDev's Eatery API and saves them

from datetime import datetime

import requests

from db import DiningHall, Food, Menu, MenuItem, db
from nutrition import food_key
from utils import ITHACA, today

EATERY_URL = "https://eatery-backend.cornellappdev.com/eateries"

# Eatery has more meal types than the app shows, so they're grouped into three
MEALS = {
    "BREAKFAST": "breakfast",
    "BRUNCH": "lunch",
    "LUNCH": "lunch",
    "LATE_LUNCH": "lunch",
    "DINNER": "dinner",
    "LATE_NIGHT": "dinner",
}


def sync_menus():
    # downloads every dining hall's menus, and raises requests.RequestException if Eatery is down
    response = requests.get(EATERY_URL, timeout=20)
    response.raise_for_status()
    return save_menus(response.json())


def save_menus(eateries):
    # replaces today's and future menus with the ones from Eatery while keeping past menus
    # returns the number of dining halls and the number of meals saved
    dining_halls = [
        eatery for eatery in eateries
        if eatery.get("cornellDining") and "DINING_ROOM" in eatery.get("eateryTypes", [])
    ]
    if not dining_halls:
        raise ValueError("Eatery did not return any dining halls.")

    for menu in Menu.query.filter(Menu.date >= today()).all():
        db.session.delete(menu)

    foods = {food.key: food for food in Food.query.all()}  # loads every food once instead of one query per item
    meal_count = 0
    for eatery in dining_halls:
        hall = save_hall(eatery)
        for event in eatery.get("events", []):
            if event.get("type") in MEALS and save_menu(hall, event, foods):
                meal_count += 1

    db.session.commit()
    return len(dining_halls), meal_count


def save_hall(eatery):
    # creates or updates a dining hall from Eatery's data
    hall = db.session.get(DiningHall, eatery["cornellId"])
    if hall is None:
        hall = DiningHall(id=eatery["cornellId"])
        db.session.add(hall)
    hall.name = eatery["name"]
    hall.campus_area = (eatery.get("campusArea") or "").lower()
    hall.location = eatery.get("location") or ""
    return hall


def save_menu(hall, event, foods):
    # saves one meal, but returns False for past meals since an earlier sync already saved them
    start = datetime.fromisoformat(event["startTimestamp"])
    end = datetime.fromisoformat(event["endTimestamp"])
    date = start.astimezone(ITHACA).date().isoformat()
    if date < today():
        return False

    menu = Menu(
        date=date,
        meal=MEALS[event["type"]],
        start_time=int(start.timestamp()),
        end_time=int(end.timestamp()),
    )
    menu.hall = hall
    db.session.add(menu)

    for category in event.get("menu") or []:
        station = category["name"].strip()
        if station.lower() == "special menu event":
            continue  # holds event announcements, not food
        for entry in category.get("items") or []:
            name = entry["name"].strip()
            key = food_key(name)
            if not key:
                continue
            if key not in foods:
                foods[key] = Food(name=name, key=key)
                db.session.add(foods[key])
            item = MenuItem(station=station)
            item.food = foods[key]
            menu.items.append(item)
    return True

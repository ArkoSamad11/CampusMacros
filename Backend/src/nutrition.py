"""Look up comparable USDA foods without inventing missing nutrition."""

import math
import re
import time

import requests

from db import Dish, Menu, Menuitem, db
from dining import ithaca_now


BASE = "https://api.nal.usda.gov/fdc/v1"
FOOD_DATA_TYPES = ("Survey (FNDDS)", "Foundation", "SR Legacy")
MACRO_IDS = {1003: "protein", 1005: "carbs", 1004: "fat"}
# USDA reports Foundation Food energy under the Atwater IDs.
ENERGY_IDS = (1008, 2048, 2047)
MENU_CATEGORY_WORDS = (
    {"salad", "bar"},
    {"hot", "beverages"},
    {"cold", "beverages"},
    {"continental", "breakfast"},
    {"assorted", "desserts"},
    {"cakes", "desserts"},
    {"lettuce", "tomato", "onion", "pickles"},
)
CATEGORY_SPELLINGS = {
    "ssalad": "salad",
    "conitnental": "continental",
    "breafkast": "breakfast",
}


def tokens(value):
    name = value.casefold().replace("’", "").replace("'", "")
    words = re.findall(r"[^\W_]+", name)
    if words and words[-1] == "nfs":
        words.pop()  # USDA's suffix for "not further specified."
    return tuple(sorted(words))


# Use the same word order and punctuation rules for reviewed references.
REFERENCE_FOODS = {
    tokens("Egg Salad"): (2707182, "Egg salad, made with mayonnaise"),
    tokens("French Fries"): (2709456, "Potato, french fries, NFS"),
    tokens("Pocketless Pita"): (2707616, "Bread, pita"),
    tokens("Seasoned Spiral French Fries"): (2709456, "Potato, french fries, NFS"),
    tokens("Tabbouleh"): (2709131, "Tabbouleh"),
    tokens("Tuna Salad"): (175160, "Fish, tuna salad"),
}


def _matching_words(name):
    words = tokens(name)
    if words == ("chicken", "organe"):
        return ("chicken", "orange")
    return words


def _is_menu_category(name):
    words = {CATEGORY_SPELLINGS.get(word, word) for word in tokens(name)}
    for category in MENU_CATEGORY_WORDS:
        if category.issubset(words):
            return True
    return False


def lookup(name, api_key, session):
    if _is_menu_category(name):
        return None
    requested = _matching_words(name)
    reference = REFERENCE_FOODS.get(requested)
    if reference is not None:
        fdc_id, description = reference
        match = _reference_nutrition(fdc_id, description, api_key, session)
        if match is not None:
            return match

    if len(requested) < 2:
        return None  # Labels such as “rice” do not identify a preparation.
    response = session.post(
        f"{BASE}/foods/search",
        params={"api_key": api_key},
        json={"query": " ".join(requested), "pageSize": 25, "dataType": list(FOOD_DATA_TYPES)},
        timeout=15,
    )
    response.raise_for_status()
    matches = []
    for food in response.json().get("foods", []):
        if food.get("dataType") in FOOD_DATA_TYPES and tokens(food.get("description", "")) == requested:
            matches.append(food)
    # Try a few matching records in case one is missing nutrients.
    matches.sort(key=lambda food: FOOD_DATA_TYPES.index(food["dataType"]))
    for food in matches[:3]:
        match = _reference_nutrition(food["fdcId"], food["description"], api_key, session)
        if match is not None:
            return match
    return None


def _reference_nutrition(fdc_id, description, api_key, session):
    response = session.get(f"{BASE}/food/{fdc_id}", params={"api_key": api_key}, timeout=15)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    food = response.json()
    reference_name = food.get("description", "")
    if tokens(reference_name) != tokens(description):
        return None

    values = {}
    energy = {}
    for row in food.get("foodNutrients", []):
        nutrient = row.get("nutrient", {})
        nutrient_id = nutrient.get("id")
        unit = nutrient.get("unitName", "").upper()
        amount = row.get("amount")
        if not valid(amount):
            continue
        if nutrient_id in ENERGY_IDS and unit == "KCAL":
            energy[nutrient_id] = amount
        if nutrient_id in MACRO_IDS and unit == "G":
            values[MACRO_IDS[nutrient_id]] = amount

    for nutrient_id in ENERGY_IDS:
        if nutrient_id in energy:
            values["calories"] = energy[nutrient_id]
            break
    if len(values) != 4:
        return None
    return values, fdc_id, reference_name


def valid(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def store_usda(dish, match):
    values, fdc_id, reference_name = match
    dish.calories = values["calories"]
    dish.protein = values["protein"]
    dish.carbs = values["carbs"]
    dish.fat = values["fat"]
    dish.serving_description = f"100 g of USDA reference: {reference_name}"
    dish.nutrition_source = "usda"
    dish.nutrition_source_url = f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients"


def enrich_nutrition(api_key, limit, retry_unmatched=False):
    now = int(time.time())
    today = ithaca_now().date().isoformat()
    retry_before = now - 7 * 86400
    # Join dishes to their currently listed menu items and dated menus.
    query = Dish.query.join(Menuitem).join(Menu)
    query = query.filter(Dish.catalog_key.isnot(None), Dish.nutrition_source.is_(None))
    query = query.filter(Menu.published.is_(True), Menuitem.listed.is_(True), Menu.service_date >= today)
    if retry_unmatched:
        query = query.filter(Dish.usda_checked_at.isnot(None))
    else:
        query = query.filter(db.or_(Dish.usda_checked_at.is_(None), Dish.usda_checked_at < retry_before))
    candidate_ids = []
    for dish_id, name in query.with_entities(Dish.id, Dish.name).distinct().order_by(Dish.id).all():
        if _is_menu_category(name):
            continue
        candidate_ids.append(dish_id)
        if len(candidate_ids) == limit:
            break
    candidates = Dish.query.filter(Dish.id.in_(candidate_ids)).order_by(Dish.id).all()
    results = {}
    matched = 0
    with requests.Session() as session:
        for dish in candidates:
            key = _matching_words(dish.name)
            if key not in results:
                results[key] = lookup(dish.name, api_key, session)
            match = results[key]
            dish.usda_checked_at = now
            if match is not None:
                store_usda(dish, match)
                matched += 1
            db.session.commit()
    return {"checked": len(candidates), "matched": matched}

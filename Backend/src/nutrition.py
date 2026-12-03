"""Look up comparable USDA foods without inventing missing nutrition."""

import json
import math
import re
import time
from zipfile import ZipFile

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
    {"fruit", "yogurt", "bar"},
    {"bowl", "toppings"},
    {"hot", "beverages"},
    {"cold", "beverages"},
    {"hot", "cold", "beverage"},
    {"beverage", "bar"},
    {"continental", "breakfast"},
    {"whole", "fruit", "fresh"},
    {"assorted", "cereals"},
    {"assorted", "salads"},
    {"water", "station"},
    {"salad", "station"},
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
    tokens("Cuban Black Bean Soup"): (2707453, "Soup, bean"),
    tokens("Cornell Cuban Black Bean Soup"): (2707453, "Soup, bean"),
    tokens("Fresh Cut Fruit"): (2709287, "Fruit salad, fresh or raw, excluding citrus fruits, no dressing"),
    tokens("Fresh Fruit Salad"): (2709287, "Fruit salad, fresh or raw, excluding citrus fruits, no dressing"),
    tokens("Grilled Chicken Breast"): (2705968, "Chicken breast, grilled without sauce, skin not eaten"),
    tokens("Steamed Brown Rice"): (2708414, "Rice, brown, cooked, no added fat"),
    tokens("Hard Boiled Eggs"): (2707154, "Egg, whole, boiled or poached"),
    tokens("Quinoa"): (2708399, "Quinoa, NS as to fat"),
    tokens("Steamed Edamame"): (2707436, "Edamame, cooked"),
    tokens("Traditional Hummus"): (2707402, "Hummus, plain"),
    tokens("Cornell Egg Drop Soup"): (2707282, "Soup, egg drop"),
    tokens("Steamed Green Beans"): (2709852, "Green beans, fresh, cooked, no added fat"),
    tokens("Simply Steamed Green Beans"): (2709852, "Green beans, fresh, cooked, no added fat"),
    tokens("Steamed Broccoli"): (2709645, "Broccoli, fresh, cooked, no added fat"),
    tokens("Steamed Carrots"): (2709664, "Carrots, fresh, cooked, no added fat"),
    tokens("Steamed Cauliflower"): (2709897, "Cauliflower, fresh, cooked, no added fat"),
    tokens("Simply Steamed Fresh Cauliflower"): (2709897, "Cauliflower, fresh, cooked, no added fat"),
    tokens("Steamed Jasmine Rice"): (2708408, "Rice, white, cooked, no added fat"),
    tokens("Steamed White Rice"): (2708408, "Rice, white, cooked, no added fat"),
    tokens("Scrambled Eggs"): (2707198, "Egg omelet or scrambled egg, NS as to fat"),
    tokens("Cheese Pizza"): (2708614, "Pizza, cheese, from restaurant or fast food, NS as to type of crust"),
    tokens("Pepperoni Pizza"): (2708638, "Pizza with pepperoni, from restaurant or fast food, NS as to type of crust"),
    tokens("Plain Greek Yogurt"): (2705421, "Yogurt, Greek, NS as to type of milk, plain"),
    tokens("Traditional Creamy Coleslaw"): (2709815, "Coleslaw"),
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
    return _nutrition_from_record(food, fdc_id)


def _nutrition_from_record(food, fdc_id):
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
    return values, fdc_id, food["description"]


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


def import_fndds(archive_path):
    with ZipFile(archive_path) as archive:
        with archive.open("surveyDownload.json") as data:
            foods = json.load(data)["SurveyFoods"]

    by_id = {}
    by_name = {}
    for food in foods:
        fdc_id = food["fdcId"]
        match = _nutrition_from_record(food, fdc_id)
        if match is None:
            continue
        by_id[fdc_id] = match
        name = tokens(food["description"])
        by_name.setdefault(name, []).append(match)

    dishes = Dish.query.join(Menuitem).join(Menu).filter(
        Dish.catalog_key.isnot(None), Dish.nutrition_source.is_(None),
        Menu.published.is_(True), Menuitem.listed.is_(True),
        Menu.service_date >= ithaca_now().date().isoformat(),
    ).distinct().all()
    count = 0
    for dish in dishes:
        if _is_menu_category(dish.name):
            continue
        name = _matching_words(dish.name)
        reference = REFERENCE_FOODS.get(name)
        if reference is not None:
            match = by_id.get(reference[0])
            if match is None or tokens(match[2]) != tokens(reference[1]):
                continue
        else:
            matches = by_name.get(name, [])
            if len(name) < 2 or len(matches) != 1:
                continue
            match = matches[0]
        store_usda(dish, match)
        count += 1
    db.session.commit()
    return count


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

# finds calories and macros for a food the first time something needs them, in three steps
# 1. our own database, where every earlier lookup is saved for good
# 2. USDA FoodData Central
# 3. a Gemini web search, only when USDA has no match

import os
import re
from concurrent.futures import ThreadPoolExecutor, wait

import requests

import gemini
from db import MACROS, Food, db

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_DATA_TYPES = ["Foundation", "SR Legacy", "Survey (FNDDS)", "Branded"]
# USDA nutrient IDs, where Foundation foods report energy under 2047 or 2048 instead of 1008
USDA_NUTRIENTS = {1008: "calories", 2047: "calories", 2048: "calories", 1003: "protein", 1005: "carbs", 1004: "fat"}
# how many foods add_nutrition_to_foods searches for at the same time
SEARCH_THREADS = 10


def words(text):
    # returns the lowercase words and numbers in the text
    return re.findall(r"[a-z0-9]+", text.lower())


def food_key(name):
    # returns a lookup key that ignores case, punctuation, and word order
    # so "Fried Vegan Tenders" and "vegan tenders, fried" are saved as the same food
    return " ".join(sorted(words(name)))


def look_up_food(name):
    # returns the food for this name and searches for its nutrition the first time it's asked for
    # raises gemini.GeminiError if the web search is needed but Gemini can't be reached
    key = food_key(name)
    food = Food.query.filter_by(key=key).first()
    if food is None:
        food = Food(name=name.strip(), key=key)
        db.session.add(food)
        db.session.commit()
    if not food.checked:
        add_nutrition(food)
    return food


def add_nutrition(food):
    # searches for a food's nutrition and saves it
    save_nutrition(food, find_nutrition(food.name))
    db.session.commit()


def add_nutrition_to_foods(foods, time_limit):
    # searches for many foods at once, and any not done within time_limit seconds are tried next time
    pool = ThreadPoolExecutor(max_workers=SEARCH_THREADS)
    searches = []
    futures = []
    for food in foods:
        search = pool.submit(find_nutrition, food.name)
        searches.append((food, search))
        futures.append(search)
    wait(futures, timeout=time_limit)
    pool.shutdown(wait=False, cancel_futures=True)

    for food, search in searches:
        if not search.done() or search.cancelled():
            continue
        if search.exception() is not None:
            print(f"Search failed for {food.name}: {search.exception()}")
            continue
        save_nutrition(food, search.result())
    db.session.commit()


def find_nutrition(name):
    # returns a food's nutrition from USDA or the web, or None if neither has it
    try:
        nutrition = search_usda(name)
    except requests.RequestException as error:
        print(f"USDA search failed for {name}: {error}")
        nutrition = None

    if nutrition is None:
        nutrition = gemini.search_nutrition(name)
        if nutrition is not None and not is_believable(nutrition):
            nutrition = None
    return nutrition


def save_nutrition(food, nutrition):
    # copies the nutrition onto the food and marks it checked so it's never searched again
    if nutrition is not None:
        food.serving = nutrition["serving"]
        food.calories = nutrition["calories"]
        food.protein = nutrition["protein"]
        food.carbs = nutrition["carbs"]
        food.fat = nutrition["fat"]
        food.source = nutrition["source"]
        food.source_name = nutrition["source_name"]
    food.checked = True


def search_usda(name):
    # returns nutrition per 100 g for the closest USDA match, or None if nothing matches
    response = requests.post(
        USDA_SEARCH_URL,
        params={"api_key": os.environ.get("USDA_API_KEY") or "DEMO_KEY"},
        json={"query": name, "dataType": USDA_DATA_TYPES, "pageSize": 25},
        timeout=15,
    )
    response.raise_for_status()

    # USDA descriptions name the food first and add details after commas, like "Chicken breast, grilled without sauce"
    # a result matches when it has every word the user typed and the part before the first comma adds no new words
    # so "Chicken breast sandwich, grilled" doesn't match "grilled chicken breast"
    # branded products come last because their labels vary a lot from the typical food
    wanted = set(words(name))
    matches = []
    for result in response.json().get("foods", []):
        description = result.get("description", "")
        description_words = set(words(description))
        food_words = set(words(description.split(",")[0]))
        if wanted.issubset(description_words) and food_words.issubset(wanted):
            is_branded = result.get("dataType") == "Branded"
            matches.append((is_branded, len(description_words - wanted), result))
    matches.sort(key=lambda match: (match[0], match[1]))

    for _, _, result in matches:
        nutrition = read_usda_nutrients(result)
        if nutrition is not None:
            return nutrition
    return None


def read_usda_nutrients(result):
    # returns the four macros from one USDA search result, or None if any are missing
    values = {}
    for nutrient in result.get("foodNutrients", []):
        macro = USDA_NUTRIENTS.get(nutrient.get("nutrientId"))
        amount = nutrient.get("value")
        if macro is None or macro in values or not isinstance(amount, (int, float)):
            continue
        if macro == "calories" and nutrient.get("unitName") != "KCAL":
            continue
        values[macro] = amount

    if len(values) < 4:
        return None
    values["serving"] = "100 g"
    values["source"] = "usda"
    values["source_name"] = "USDA FoodData Central: " + result["description"]
    return values


def is_believable(nutrition):
    # checks numbers from a web search before they're saved
    # protein and carbs have 4 calories per gram and fat has 9, so the macros should roughly add up to the calories
    if not isinstance(nutrition.get("serving"), str) or not nutrition["serving"].strip():
        return False
    for macro in MACROS:
        value = nutrition.get(macro)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
            return False
    calories_from_macros = 4 * nutrition["protein"] + 4 * nutrition["carbs"] + 9 * nutrition["fat"]
    allowed_difference = max(40, 0.25 * nutrition["calories"])
    return abs(nutrition["calories"] - calories_from_macros) <= allowed_difference

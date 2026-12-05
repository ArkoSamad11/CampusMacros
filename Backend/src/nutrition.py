# finds calories and macros for a food the first time something needs them
# 1. our own database, where every earlier lookup is saved for good
# 2. USDA FoodData Central
# 3. a Gemini web search, only when USDA has no match
# 4. a Gemini estimate, when the web search has no usable numbers
# a menu also estimates every dish that still has no nutrition, in batches, so the numbers are ready to show

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

import gemini
from db import MACROS, Food, db

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_DATA_TYPES = ["Foundation", "SR Legacy", "Survey (FNDDS)", "Branded"]
# USDA nutrient IDs, where Foundation foods report energy under 2047 or 2048 instead of 1008
USDA_NUTRIENTS = {1008: "calories", 2047: "calories", 2048: "calories", 1003: "protein", 1005: "carbs", 1004: "fat"}
# how many foods fill_from_usda searches for at the same time
SEARCH_THREADS = 10
# how many dishes one Gemini estimate covers, so a menu stays one or two calls
PREDICT_BATCH = 25
# words that say how a dining hall serves a dish, not which food it is
QUALIFIERS = {
    "fresh", "cut", "sliced", "slice", "slices", "style", "cornell", "vegan", "vegetarian", "gluten",
    "free", "homemade", "house", "local", "our", "the", "and", "with", "roasted", "steamed", "grilled",
    "baked", "fried", "spicy", "classic", "dairy", "bar", "choice", "chef", "assorted", "hot", "cold",
    "special", "day", "today", "side", "sides", "served", "made", "from", "in", "of", "a", "to", "on",
    "marinade",
}
# a USDA hit that adds one of these is a different food, such as salad dressing for "salad bar" or dry pasta
REJECT_WORDS = {
    "dressing", "vinaigrette", "liquor", "beer", "wine", "ale", "soda", "whiskey", "cocktail", "liqueur",
    "dry", "uncooked", "puffed", "flour", "powder", "mix", "dehydrated",
}
# USDA starts some names with a category, like "Fish, pollock, raw", which is fine when the dish doesn't say it
USDA_CATEGORIES = {"soup", "fish", "egg", "restaurant", "beverage"}
# brands list these by dry weight, which has about 2.5 times the calories of what's served
SOLD_DRY = {"pasta", "rice", "orzo", "quinoa", "couscous", "oat", "oatmeal", "noodle", "spaghetti", "penne", "grain"}
# after a Gemini error, estimates wait a minute, since the free quota resets every minute
GEMINI_PAUSE_SECONDS = 60
# a food Gemini skipped is tried again an hour later instead of on every menu load
MISSED_RETRY_SECONDS = 60 * 60
# food id -> the time a skipped food can be tried again
_missed_until = {}
_gemini_paused_until = 0
_estimate_lock = threading.Lock()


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


def find_nutrition(name):
    # returns a food's nutrition from USDA, the web, or a Gemini estimate, or None if none of them has it
    # raises gemini.GeminiError when the estimate is needed but Gemini can't be reached
    try:
        nutrition = search_usda(name)
    except requests.RequestException as error:
        print(f"USDA search failed for {name}: {error}")
        nutrition = None

    if nutrition is None:
        try:
            nutrition = gemini.search_nutrition(name)
        except gemini.GeminiError as error:
            print(f"Web nutrition search failed for {name}: {error}")
            nutrition = None
        if nutrition is not None and not is_believable(nutrition):
            nutrition = None

    if nutrition is None:
        nutrition = estimate_one(name)
    return nutrition


def predict_missing_nutrition(foods):
    # estimates calories and macros for foods that don't have them yet, and saves the estimates
    # foods that already have nutrition are left as they are
    # raises gemini.GeminiError when Gemini can't be reached; estimates saved earlier in this call are kept
    global _gemini_paused_until
    foods = unique_foods(foods)
    if not foods or all(food.calories is not None for food in foods):
        return

    with _estimate_lock:
        pending = []
        for food in foods:
            db.session.refresh(food)
            if food.calories is not None:
                _missed_until.pop(food.id, None)
            elif _missed_until.get(food.id, 0) <= time.time():
                pending.append(food)
        if not pending:
            return

        saved_count = fill_from_usda(pending)
        if saved_count:
            db.session.commit()
        pending = [food for food in pending if food.calories is None]
        if not pending or time.time() < _gemini_paused_until:
            for food in pending:
                _missed_until[food.id] = _gemini_paused_until
            if saved_count:
                print(f"Saved USDA nutrition for {saved_count} foods.")
            return

        for start in range(0, len(pending), PREDICT_BATCH):
            batch = pending[start:start + PREDICT_BATCH]
            try:
                saved_count += estimate_batch(batch)
            except gemini.GeminiError:
                _gemini_paused_until = time.time() + GEMINI_PAUSE_SECONDS
                db.session.commit()
                raise
            db.session.commit()
            missed = [food for food in batch if food.calories is None]
            for food in missed:
                _missed_until[food.id] = time.time() + MISSED_RETRY_SECONDS
            if missed:
                print("No nutrition estimate for: " + ", ".join(food.name for food in missed))
        if saved_count:
            print(f"Estimated nutrition for {saved_count} foods.")


def foods_on(menus_or_plans):
    # returns each food on these menus or meal plans once
    foods = []
    for group in menus_or_plans:
        for item in group.items:
            foods.append(item.food)
    return unique_foods(foods)


def unique_foods(foods):
    # returns the foods once each, in the order they were given
    found = {}
    for food in foods:
        if food.id is not None:
            found[food.id] = food
    return list(found.values())


def estimate_one(name):
    # returns a Gemini estimate for one food, or None if the numbers aren't usable
    # raises gemini.GeminiError when Gemini can't be reached
    estimates = gemini.predict_macros([{"id": food_key(name), "name": name}])
    if not estimates:
        return None
    return nutrition_from_estimate(estimates[0])


def estimate_batch(foods):
    # saves Gemini estimates for this batch and retries the ones it skipped
    # returns how many foods got an estimate
    apply_estimates(foods, gemini.predict_macros(estimate_payload(foods)))
    missed = [food for food in foods if food.calories is None]
    saved = len(foods) - len(missed)
    if missed and (saved == 0 or len(missed) <= 5):
        apply_estimates(missed, gemini.predict_macros(estimate_payload(missed)))
    return len([food for food in foods if food.calories is not None])


def estimate_payload(foods):
    # the id is the food's lookup key so the reply can be matched even if the name changes a little
    return [{"id": food.key, "name": food.name} for food in foods]


def apply_estimates(foods, estimates):
    # copies usable estimates onto the matching foods
    by_key = {}
    for estimate in estimates:
        label = estimate.get("id") or estimate.get("name")
        if isinstance(label, str) and label.strip():
            by_key[food_key(label)] = estimate
    for food in foods:
        nutrition = nutrition_from_estimate(by_key.get(food.key))
        if nutrition is None and len(foods) == 1 and estimates:
            nutrition = nutrition_from_estimate(estimates[0])
        if nutrition is not None:
            save_nutrition(food, nutrition)


def as_number(value):
    # returns the value as a float, or None when it isn't a usable number
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"\d+(?:\.\d+)?", value.replace(",", ""))
        if match:
            return float(match.group(0))
    return None


def nutrition_from_estimate(estimate):
    # turns one Gemini estimate into the nutrition dict save_nutrition expects, or None
    if not isinstance(estimate, dict):
        return None
    serving = estimate.get("serving")
    if not isinstance(serving, str) or not serving.strip():
        serving = "1 serving"
    nutrition = {
        "serving": serving.strip()[:120],
        "source": "ai",
        "source_name": "Gemini estimate",
    }
    limits = {"calories": 2500, "protein": 400, "carbs": 400, "fat": 400}
    for macro, limit in limits.items():
        value = as_number(estimate.get(macro))
        if value is None or value < 0 or value > limit:
            return None
        nutrition[macro] = value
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


def core_words(name):
    # drops dining-hall wording so "Fresh Cut Pineapple" can match USDA's "Pineapple, raw"
    found = [word for word in words(name) if word not in QUALIFIERS and len(word) > 2]
    if found:
        return found
    return [word for word in words(name) if word not in {"the", "and", "with", "of", "a"}]


def singular(word):
    # drops a plural s so "Eggs" can match USDA's "Egg"
    if word.endswith("s") and len(word) > 3:
        return word[:-1]
    return word


def food_words(text):
    # returns the words in the text that can name a food, without plurals
    found = set()
    for word in words(text):
        if len(word) > 2:
            found.add(singular(word))
    return found


def main_food(name):
    # returns the dish before "with", like "Orzo Pasta" from "Orzo Pasta with Olive Oil & Herbs"
    return re.split(r"\bwith\b", name, flags=re.IGNORECASE)[0]


def usda_queries(name):
    # tries the whole dish first, then the main dish before "with", then its last two words
    core = core_words(name)
    main = core_words(main_food(name)) or core
    queries = [" ".join(core), " ".join(main), " ".join(main[-2:])]
    ordered = []
    for query in queries:
        if query and query not in ordered:
            ordered.append(query)
    return ordered or [name.strip()]


def fill_from_usda(foods):
    # looks up many foods in USDA at once and saves the ones that match
    # returns how many foods got nutrition
    if not foods:
        return 0
    pool = ThreadPoolExecutor(max_workers=SEARCH_THREADS)
    searches = {pool.submit(search_usda, food.name): food for food in foods}
    saved = 0
    try:
        for search in as_completed(searches):
            food = searches[search]
            try:
                nutrition = search.result()
            except requests.RequestException as error:
                print(f"USDA search failed for {food.name}: {error}")
                continue
            if nutrition is not None:
                save_nutrition(food, nutrition)
                saved += 1
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return saved


def search_usda(name):
    # returns nutrition per 100 g for the closest USDA match, or None if nothing matches
    # raises requests.RequestException when USDA can't be reached
    for query in usda_queries(name):
        nutrition = usda_for_query(name, query)
        if nutrition is not None:
            return nutrition
    return None


def usda_for_query(name, query):
    # returns nutrition for one USDA search, or None when every result is a different food
    response = requests.post(
        USDA_SEARCH_URL,
        params={"api_key": os.environ.get("USDA_API_KEY") or "DEMO_KEY"},
        json={"query": query, "dataType": USDA_DATA_TYPES, "pageSize": 50},
        timeout=15,
    )
    response.raise_for_status()

    # every word of this search has to be in the description
    # a branded food is only used when USDA's own foods have no match, since labels vary
    wanted = food_words(query)
    branded_match = None
    for result in response.json().get("foods", []):
        description = result.get("description", "")
        if not wanted.issubset(food_words(description)):
            continue
        is_branded = result.get("dataType") == "Branded"
        if not is_same_food(name, description, is_branded):
            continue
        nutrition = read_usda_nutrients(result)
        if nutrition is None:
            continue
        if not is_branded:
            return nutrition
        if branded_match is None:
            branded_match = nutrition
    return branded_match


def is_same_food(name, description, is_branded):
    # checks that a USDA food is the dish itself and not a different food that shares a word
    # like "Syrup" for "Pancakes with Syrup" or "Lemon Chicken Orzo Soup" for "Lentil Soup with Orzo & Lemon"
    dish_words = food_words(name)
    description_words = food_words(description)
    if (REJECT_WORDS & description_words) - dish_words:
        return False
    if is_branded and food_words(main_food(name)) & SOLD_DRY:
        return False

    # "Pizza, no cheese" isn't "Cheese Pizza"
    description_list = words(description)
    for index in range(len(description_list) - 1):
        if description_list[index] in ("no", "without") and singular(description_list[index + 1]) in dish_words:
            return False

    # USDA names the food before the first comma, so any new word there means a different food or a brand
    # it's compared to the dish before "with", so "Pancake syrup" doesn't match "Pancakes with Syrup"
    head = food_words(description.split(",")[0])
    main_words = food_words(main_food(name)) or dish_words
    extra = head - main_words - QUALIFIERS - USDA_CATEGORIES
    if extra:
        return False

    # the last word of the main dish is usually the food itself, so it has to be in the description
    main = core_words(main_food(name)) or core_words(name)
    if not main:
        return True
    return singular(main[-1]) in description_words


def clear_wrong_usda_matches():
    # clears saved USDA matches that is_same_food now rejects, so the menu sync looks them up again
    # USDA writes brand names in capital letters, which is how a saved match is known to be branded
    # returns how many foods were cleared
    cleared = 0
    for food in Food.query.filter_by(source="usda").all():
        description = (food.source_name or "").removeprefix("USDA FoodData Central: ")
        if is_same_food(food.name, description, description.isupper()):
            continue
        food.serving = None
        food.calories = None
        food.protein = None
        food.carbs = None
        food.fat = None
        food.source = None
        food.source_name = None
        food.checked = False
        cleared += 1
    db.session.commit()
    return cleared


def read_usda_nutrients(result):
    # returns the four macros from one USDA search result, or None if any are missing
    values = {}
    kilojoules = None
    for nutrient in result.get("foodNutrients", []):
        nutrient_id = nutrient.get("nutrientId")
        amount = nutrient.get("value")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool):
            continue
        if nutrient_id == 1062 and str(nutrient.get("unitName", "")).upper() == "KJ":
            kilojoules = amount
        macro = USDA_NUTRIENTS.get(nutrient_id)
        if macro is None or macro in values:
            continue
        if macro == "calories" and nutrient.get("unitName") != "KCAL":
            continue
        values[macro] = amount

    if "calories" not in values and kilojoules is not None:
        values["calories"] = round(kilojoules / 4.184, 1)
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

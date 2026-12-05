# picks dishes from one dining hall's menu that make a realistic meal close to a calorie goal

from itertools import combinations, product

from nutrition import words

SERVING_OPTIONS = (0.5, 1, 1.5, 2)
MAX_DISHES = 3

# only the 8 dishes with the most protein per calorie and the 6 largest sides are tried
# that keeps it to about 25,000 plates, which takes a fraction of a second
PROTEIN_CANDIDATES = 8
SIDE_CANDIDATES = 6

# a balanced meal gets at least 15% of its calories from protein, and protein has 4 calories per gram
MIN_PROTEIN_SHARE = 0.15

# toppings, condiments, and menu headings are skipped because they aren't meals
# they're found by a word anywhere in the name ("Grated Parmesan Cheese") or by the last word ("Ranch Dressing")
SKIP_WORDS = {"grated", "shredded", "crumbled", "diced", "assorted", "station", "service", "bar", "choice", "own"}
CONDIMENT_LAST_WORDS = {
    "dressing", "vinaigrette", "sauce", "gravy", "salsa", "relish", "ketchup", "mustard", "mayonnaise",
    "syrup", "honey", "jam", "jelly", "butter", "topping", "toppings", "croutons", "sprinkles",
    "seasoning", "pickles", "onion", "onions", "scallions", "garnish", "condiments", "marinade", "brine",
    "chutney", "pesto", "beverage", "beverages",
}


def is_condiment(name):
    # returns True for toppings, condiments, and menu headings
    name_words = words(name)
    if not name_words:
        return True
    return bool(SKIP_WORDS & set(name_words)) or name_words[-1] in CONDIMENT_LAST_WORDS


def plan_meal(foods, calories, min_protein=0, stay_under=False):
    # returns the best plate as (food, servings) pairs, or None if nothing works
    # the plate needs min_protein grams of protein, and at least 15% of its calories from protein when possible
    # when stay_under is True, the plate can't go over the calorie goal
    dishes = []
    for food in foods:
        if food.calories is not None and food.calories >= 30 and not is_condiment(food.name):
            dishes.append(food)
    candidates = pick_candidates(dishes)

    balanced_protein = max(min_protein, MIN_PROTEIN_SHARE * calories / 4)
    plate = best_plate(candidates, calories, balanced_protein, stay_under)
    if plate is None and balanced_protein > min_protein:
        plate = best_plate(candidates, calories, min_protein, stay_under)
    return plate


def pick_candidates(dishes):
    # returns the most protein-dense dishes plus the largest sides
    by_protein = sorted(dishes, key=lambda food: food.protein / food.calories, reverse=True)
    protein_dishes = by_protein[:PROTEIN_CANDIDATES]
    sides = sorted(by_protein[PROTEIN_CANDIDATES:], key=lambda food: food.calories, reverse=True)
    return protein_dishes + sides[:SIDE_CANDIDATES]


def best_plate(candidates, calories, min_protein, stay_under):
    # tries every plate of 1 to 3 dishes and returns the best one, comparing plates by
    # 1. closeness to the calorie goal, where plates within 25 kcal count as equally close
    # 2. two or three dishes over one
    # 3. fewer unusual portions, meaning anything other than 1 serving
    # 4. more protein
    best = None
    best_score = None
    for dish_count in range(1, MAX_DISHES + 1):
        for dishes in combinations(candidates, dish_count):
            for servings in product(SERVING_OPTIONS, repeat=dish_count):
                total_calories = sum(food.calories * amount for food, amount in zip(dishes, servings))
                total_protein = sum(food.protein * amount for food, amount in zip(dishes, servings))
                if total_protein < min_protein:
                    continue
                if stay_under and total_calories > calories:
                    continue

                closeness = round(abs(total_calories - calories) / 25)
                single_dish = dish_count == 1
                unusual_portions = sum(1 for amount in servings if amount != 1)
                score = (closeness, single_dish, unusual_portions, -total_protein)
                if best_score is None or score < best_score:
                    best = list(zip(dishes, servings))
                    best_score = score
    return best

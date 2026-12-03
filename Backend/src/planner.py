"""Picks dishes from one dining hall's menu that add up close to a calorie goal."""

from itertools import combinations, product

SERVING_OPTIONS = (0.5, 1, 1.5, 2)
MAX_DISHES = 3
# Only the 12 most protein-dense dishes are tried. That is about 15,000 plates,
# which takes a fraction of a second. Trying every dish on a 100-item menu would not.
MAX_CANDIDATES = 12


def plan_meal(foods, calories, min_protein=0, stay_under=False):
    """
    Returns the best plate as a list of (food, servings) pairs, or None if nothing works.
    The best plate has enough protein and is the closest to the calorie goal.
    When `stay_under` is True, plates above the goal are not allowed.
    """
    candidates = [food for food in foods if food.calories]
    candidates.sort(key=lambda food: food.protein / food.calories, reverse=True)
    candidates = candidates[:MAX_CANDIDATES]

    best_plate = None
    best_difference = None
    for dish_count in range(1, MAX_DISHES + 1):
        for dishes in combinations(candidates, dish_count):
            for servings in product(SERVING_OPTIONS, repeat=dish_count):
                total_calories = sum(food.calories * amount for food, amount in zip(dishes, servings))
                total_protein = sum(food.protein * amount for food, amount in zip(dishes, servings))
                if total_protein < min_protein:
                    continue
                if stay_under and total_calories > calories:
                    continue
                difference = abs(total_calories - calories)
                if best_difference is None or difference < best_difference:
                    best_plate = list(zip(dishes, servings))
                    best_difference = difference
    return best_plate

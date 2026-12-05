# the CampusMacros chatbot, where Gemini writes the replies
# Gemini can call three Python functions (tools) to read menus, look up nutrition, and build meals

import gemini
from db import DiningHall, Menu, describe_plate
from nutrition import look_up_food, predict_missing_nutrition
from planner import plan_meal
from utils import clock_time, now_in_ithaca, parse_date

INSTRUCTIONS = """You are CampusMacros, a friendly nutrition assistant for Cornell University dining halls.
It is {now} in Ithaca.

Use the tools instead of guessing:
- look_up_calories for any question about a food's calories or macros. Give the per-serving numbers
  it returns along with the serving size. If the user asked about a different amount, scale the
  numbers and say so. Call the source "USDA data" when it is USDA and "an estimate from a web search"
  when it is AI.
- get_menu for questions about what dining halls are serving.
- build_meal when the user wants a meal for a calorie goal. Set stay_under to true only for a hard
  limit such as "under 800" or "at most 800". "~800" or "about 800" means false. Use 0 for
  min_protein unless the user asks for protein.

Campus areas are north, west, and central. Pass an empty string for a campus area, hall, or date the
user did not mention. An empty date means today. If the user does not name a meal, pick the next
meal based on the current time.

Follow-up messages usually change one detail of the previous request. For example, after
"~800 calorie dinner on North Campus", the message "what about West Campus?" means an ~800 calorie
dinner on West Campus. Keep the earlier calorie goal, protein goal, meal, and date unless the user
changes them.

Only recommend dishes that a tool returned, and use the totals the tool calculated. If a tool
returns an error, explain it plainly. Do not give medical or allergy advice.

How to write replies:
- Keep them short: one sentence, then a few bullet lines starting with "• ".
- The app shows every build_meal plan as a card with its dishes, so do not list the dishes again.
  Give one line per dining hall with its total calories and protein, and name halls with no match.
- Use plain text. You may bold a hall or food name with **double asterisks**, but do not use
  headings, tables, or numbered lists."""


def answer(message, history):
    # returns Gemini's reply and every meal build_meal suggested, so the app can let the user save one
    meal_plans = []

    # the three tools below keep docstrings instead of comments
    # the Gemini SDK sends each docstring to Gemini as that tool's description

    def look_up_calories(food: str) -> dict:
        """finds calories, protein, carbs and fat for one serving of a food, such as "fried vegan tenders"."""
        try:
            found = look_up_food(food)
        except gemini.GeminiError:
            return {"error": "The nutrition search is unavailable right now."}
        if found.calories is None:
            return {"error": f"No reliable nutrition data was found for {food}."}
        return found.serialize()

    def get_menu(campus_area: str, hall: str, meal: str, date: str) -> dict:
        """
        lists the dishes served at Cornell dining halls, grouped by station.
        campus_area is "north", "west", "central" or "". hall is part of a hall name or "".
        meal is "breakfast", "lunch" or "dinner". date is YYYY-MM-DD or "" for today.
        """
        try:
            day, meal, menus = find_menus(campus_area, hall, meal, date)
        except ValueError as error:
            return {"error": str(error)}

        foods = {}
        for menu in menus:
            for item in menu.items:
                foods[item.food.id] = item.food
        try:
            predict_missing_nutrition(list(foods.values()))
        except gemini.GeminiError as error:
            print(f"Could not estimate nutrition: {error}")

        halls = []
        for dining_hall, hall_menus in group_by_hall(menus).items():
            stations = {}
            for menu in hall_menus:
                for item in menu.items:
                    label = item.food.name
                    if item.food.calories is not None:
                        label += f" ({round(item.food.calories)} kcal per {item.food.serving})"
                    stations.setdefault(item.station, [])
                    if label not in stations[item.station]:
                        stations[item.station].append(label)
            hours = [f"{clock_time(menu.start_time)}–{clock_time(menu.end_time)}" for menu in hall_menus]
            halls.append({"hall": dining_hall.name, "hours": ", ".join(hours), "stations": stations})
        return {"date": day, "meal": meal, "halls": halls}

    def build_meal(
        campus_area: str, hall: str, meal: str, date: str, calories: int, min_protein: int, stay_under: bool
    ) -> dict:
        """
        builds a meal from real dining hall dishes that is close to a calorie goal.
        returns one plan for each matching dining hall.
        campus_area is "north", "west", "central" or "". hall is part of a hall name or "".
        meal is "breakfast", "lunch" or "dinner". date is YYYY-MM-DD or "" for today.
        calories is the calorie goal, min_protein is the minimum grams of protein, and
        stay_under is true when the calorie goal is a hard limit.
        """
        if not 100 <= calories <= 5000 or not 0 <= min_protein <= 300:
            return {"error": "Use a calorie goal between 100 and 5000 and a protein goal up to 300 g."}
        try:
            day, meal, menus = find_menus(campus_area, hall, meal, date)
        except ValueError as error:
            return {"error": str(error)}

        foods = {}
        for menu in menus:
            for item in menu.items:
                foods[item.food.id] = item.food
        try:
            predict_missing_nutrition(list(foods.values()))
        except gemini.GeminiError as error:
            return {"error": str(error)}

        results = []
        for dining_hall, hall_menus in group_by_hall(menus).items():
            hall_foods = {}
            for menu in hall_menus:
                for item in menu.items:
                    hall_foods[item.food.id] = item.food
            plate = plan_meal(list(hall_foods.values()), calories, min_protein, stay_under)
            if plate is None:
                missing = [food for food in hall_foods.values() if food.calories is None]
                if missing:
                    error = "Nutrition estimates are missing for too many dishes at this hall."
                else:
                    error = "Not enough dishes with nutrition data for this goal."
                results.append({"hall": dining_hall.name, "error": error})
                continue
            plan = describe_plate(plate)
            plan["hall"] = dining_hall.name
            plan["meal"] = meal
            plan["date"] = day
            meal_plans.append(plan)
            results.append(plan)
        return {"plans": results}

    now = now_in_ithaca().strftime("%A, %B %d, %Y at %I:%M %p")
    messages = history + [{"role": "user", "content": message}]
    reply = gemini.chat(messages, INSTRUCTIONS.format(now=now), [look_up_calories, get_menu, build_meal])
    return reply, meal_plans


def find_menus(campus_area, hall, meal, date):
    # returns the date, meal, and menus for the requested place and time
    # raises ValueError for bad input
    meal = meal.lower()
    if meal not in ("breakfast", "lunch", "dinner"):
        raise ValueError("The meal must be breakfast, lunch or dinner.")
    try:
        day = parse_date(date)
    except ValueError:
        raise ValueError("Use a YYYY-MM-DD date.")

    query = Menu.query.join(DiningHall).filter(Menu.date == day, Menu.meal == meal)
    if campus_area:
        query = query.filter(DiningHall.campus_area == campus_area.lower())
    if hall:
        query = query.filter(DiningHall.name.ilike(f"%{hall}%"))
    menus = query.order_by(DiningHall.name, Menu.start_time).all()
    if not menus:
        raise ValueError(f"No dining hall menus were found for {meal} on {day}.")
    return day, meal, menus


def group_by_hall(menus):
    # returns the menus grouped by dining hall
    halls = {}
    for menu in menus:
        halls.setdefault(menu.hall, []).append(menu)
    return halls

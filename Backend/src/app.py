# the Flask app and every CampusMacros API route

import os
import time

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

import auth
import chatbot
import gemini
from db import DiningHall, Food, MealPlan, MealPlanItem, Menu, MenuItem, User, db
from nutrition import add_nutrition, look_up_food, predict_missing_nutrition
from planner import SERVING_OPTIONS
from utils import parse_date

app = Flask(__name__)
db_filename = "campusmacros.db"

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", f"sqlite:///{db_filename}")
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"timeout": 30}}
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

db.init_app(app)
with app.app_context():
    db.create_all()

MEALS = ("breakfast", "lunch", "dinner")
CHATS_PER_MINUTE = 20
MAX_HISTORY = 10


def success_response(data, code=200):
    # returns the data as JSON with a status code
    return jsonify(data), code


def failure_response(message, code=404):
    # returns an error message as JSON with a status code
    return jsonify({"error": message}), code


def read_body():
    # returns the request's JSON body, or an empty dict if it's missing or not a JSON object
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return {}
    return body


def foods_from(plans):
    # returns each food on these meal plans once
    foods = {}
    for plan in plans:
        for item in plan.items:
            foods[item.food_id] = item.food
    return list(foods.values())


def estimate_nutrition(foods):
    # fills in missing calories and macros, and still lets the page load if Gemini is down
    try:
        predict_missing_nutrition(foods)
    except gemini.GeminiError as error:
        print(f"Could not estimate nutrition: {error}")


@app.errorhandler(HTTPException)
def http_error(error):
    # returns errors like an unknown route or a wrong method as JSON instead of an HTML page
    return failure_response(error.name, error.code)


@app.errorhandler(500)
def server_error(error):
    # returns unexpected crashes as JSON instead of an HTML page
    return failure_response("Something went wrong on the server.", 500)


# users
@app.route("/api/register/", methods=["POST"])
def register():
    # creates an account and logs the user in
    body = read_body()
    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not username.strip() or not isinstance(password, str):
        return failure_response("Send a username and password.", 400)
    if len(username) > 40 or not 8 <= len(password) <= 128:
        return failure_response("Use a username up to 40 characters and a password of 8 to 128 characters.", 400)

    username = username.strip().lower()
    if User.query.filter_by(username=username).first() is not None:
        return failure_response("That username is taken.", 409)

    user = User(username=username, password_digest=auth.hash_password(password))
    db.session.add(user)
    db.session.commit()
    session = auth.start_session(user)
    data = session.serialize()
    data["user"] = user.serialize()
    return success_response(data, 201)


@app.route("/api/login/", methods=["POST"])
def login():
    # logs a user in and starts a new session
    body = read_body()
    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return failure_response("Send a username and password.", 400)

    user = User.query.filter_by(username=username.strip().lower()).first()
    if user is None or not auth.password_matches(user, password):
        return failure_response("Incorrect username or password.", 401)
    session = auth.start_session(user)
    data = session.serialize()
    data["user"] = user.serialize()
    return success_response(data)


@app.route("/api/session/", methods=["POST"])
def refresh_session():
    # gives a session new tokens in exchange for its refresh token
    refresh_token = auth.bearer_token()
    session = None
    if refresh_token:
        session = auth.renew_session(refresh_token)
    if session is None:
        return failure_response("Invalid refresh token. Please log in again.", 401)
    return success_response(session.serialize())


@app.route("/api/logout/", methods=["POST"])
def logout():
    # ends the session that sent the request
    session_token = auth.bearer_token()
    if not session_token or not auth.end_session(session_token):
        return failure_response("Invalid session token.", 401)
    return success_response({"message": "Logged out."})


# dining halls
@app.route("/api/halls/", methods=["GET"])
def get_halls():
    # returns every dining hall with its hours on the requested date
    try:
        date = parse_date(request.args.get("date"))
    except ValueError:
        return failure_response("Use a YYYY-MM-DD date.", 400)
    halls = DiningHall.query.order_by(DiningHall.name).all()
    return success_response([hall.serialize(date) for hall in halls])


@app.route("/api/halls/<int:hall_id>/menu/", methods=["GET"])
def get_menu(hall_id):
    # returns a dining hall's dishes and their nutrition for one meal
    meal = request.args.get("meal", "lunch")
    if meal not in MEALS:
        return failure_response("The meal must be breakfast, lunch or dinner.", 400)
    try:
        date = parse_date(request.args.get("date"))
    except ValueError:
        return failure_response("Use a YYYY-MM-DD date.", 400)
    hall = db.session.get(DiningHall, hall_id)
    if hall is None:
        return failure_response("Dining hall not found.")

    menus = Menu.query.filter_by(hall_id=hall_id, date=date, meal=meal).order_by(Menu.start_time).all()
    foods = {}
    for menu in menus:
        for item in menu.items:
            foods[item.food_id] = item.food
    estimate_nutrition(list(foods.values()))

    dishes = []
    for menu in menus:
        for item in menu.items:
            dishes.append(item.serialize())
    return success_response({"hall_id": hall_id, "date": date, "meal": meal, "dishes": dishes})


# foods
@app.route("/api/foods/<int:food_id>/", methods=["GET"])
def get_food(food_id):
    # returns the food that's requested and its nutrition
    food = db.session.get(Food, food_id)
    if food is None:
        return failure_response("Food not found.")
    return success_response(food.serialize())


@app.route("/api/foods/lookup/", methods=["POST"])
def lookup_food():
    # finds a food's nutrition by name, searching USDA and then the web the first time
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to look up foods.", 401)
    name = read_body().get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        return failure_response("Send a food name of 1 to 100 characters.", 400)

    try:
        food = look_up_food(name)
    except gemini.GeminiError as error:
        return failure_response(str(error), 502)
    if food.calories is None:
        return failure_response(f"No reliable nutrition data was found for {name}.")
    return success_response(food.serialize())


@app.route("/api/foods/<int:food_id>/nutrition/", methods=["POST"])
def find_menu_food_nutrition(food_id):
    # looks up nutrition for a dish on a dining hall menu, which anyone can do since each dish is searched only once
    food = db.session.get(Food, food_id)
    if food is None or MenuItem.query.filter_by(food_id=food_id).first() is None:
        return failure_response("Dish not found on any menu.")

    if not food.checked:
        try:
            add_nutrition(food)
        except gemini.GeminiError as error:
            return failure_response(str(error), 502)
    if food.calories is None:
        return failure_response(f"No reliable nutrition data was found for {food.name}.")
    return success_response(food.serialize())


# meal plans
@app.route("/api/meal-plans/", methods=["GET"])
def get_meal_plans():
    # returns the logged-in user's meal plans, newest first
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to see your meal plans.", 401)
    plans = MealPlan.query.filter_by(user_id=user.id).order_by(MealPlan.id.desc()).all()
    estimate_nutrition(foods_from(plans))
    return success_response([plan.serialize() for plan in plans])


@app.route("/api/meal-plans/<int:plan_id>/", methods=["GET"])
def get_meal_plan(plan_id):
    # returns the meal plan that's requested if it belongs to the logged-in user
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to see your meal plans.", 401)
    plan = MealPlan.query.filter_by(id=plan_id, user_id=user.id).first()
    if plan is None:
        return failure_response("Meal plan not found.")
    estimate_nutrition(foods_from([plan]))
    return success_response(plan.serialize())


@app.route("/api/meal-plans/", methods=["POST"])
def create_meal_plan():
    # creates a meal plan from a list of foods and servings
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to save meal plans.", 401)
    body = read_body()
    name = body.get("name")
    items = body.get("items")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        return failure_response("Send a name of 1 to 80 characters.", 400)
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        return failure_response("Send a list of 1 to 20 items.", 400)
    try:
        date = parse_date(body.get("date"))
    except ValueError:
        return failure_response("Use a YYYY-MM-DD date.", 400)

    name = name.strip()
    if MealPlan.query.filter_by(user_id=user.id, name=name).first() is not None:
        return failure_response("You already have a meal plan with that name.", 409)

    parsed = []
    foods = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            return failure_response("Each item needs a food_id and servings.", 400)
        food_id = item.get("food_id")
        servings = item.get("servings", 1)
        food = db.session.get(Food, food_id) if type(food_id) is int else None
        if food is None:
            return failure_response(f"Food {food_id} not found.")
        if type(servings) not in (int, float) or servings not in SERVING_OPTIONS:
            return failure_response("Servings must be 0.5, 1, 1.5 or 2.", 400)
        parsed.append((food_id, servings))
        if food.id not in seen:
            seen.add(food.id)
            foods.append(food)

    estimate_nutrition(foods)
    plan = MealPlan(user_id=user.id, name=name, date=date)
    for food_id, servings in parsed:
        plan.items.append(MealPlanItem(food_id=food_id, servings=servings))
    db.session.add(plan)
    db.session.commit()
    return success_response(plan.serialize(), 201)


@app.route("/api/meal-plans/<int:plan_id>/", methods=["DELETE"])
def delete_meal_plan(plan_id):
    # deletes a meal plan but before deletion returns the state of that meal plan
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to delete meal plans.", 401)
    plan = MealPlan.query.filter_by(id=plan_id, user_id=user.id).first()
    if plan is None:
        return failure_response("Meal plan not found.")
    estimate_nutrition(foods_from([plan]))
    deleted = plan.serialize()
    db.session.delete(plan)
    db.session.commit()
    return success_response(deleted)


# chatbot
def is_valid_history(history):
    # checks that the chat history is a short list of user and assistant messages
    if not isinstance(history, list) or len(history) > MAX_HISTORY:
        return False
    for message in history:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            return False
        content = message.get("content")
        if not isinstance(content, str) or not 1 <= len(content) <= 4000:
            return False
    return True


def use_chat_quota(user):
    # allows each user CHATS_PER_MINUTE messages per minute so one account can't use up the Gemini quota
    minute = int(time.time() // 60)
    if user.chat_minute != minute:
        user.chat_minute = minute
        user.chat_count = 0
    if user.chat_count >= CHATS_PER_MINUTE:
        return False
    user.chat_count += 1
    db.session.commit()
    return True


@app.route("/api/chat/", methods=["POST"])
def chat():
    # sends a message to the Gemini chatbot and returns its reply and any meals it built
    user = auth.current_user()
    if user is None:
        return failure_response("Log in to use the chatbot.", 401)
    body = read_body()
    message = body.get("message")
    history = body.get("history", [])
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 1000:
        return failure_response("Send a message of 1 to 1000 characters.", 400)
    if not is_valid_history(history):
        return failure_response(
            f"History must be a list of up to {MAX_HISTORY} messages with a role of user or assistant.", 400
        )
    if not use_chat_quota(user):
        return failure_response("You're sending messages too quickly. Try again in a minute.", 429)

    try:
        reply, meal_plans = chatbot.answer(message.strip(), history)
    except gemini.GeminiError as error:
        return failure_response(str(error), 502)
    return success_response({"reply": reply, "meal_plans": meal_plans})


if __name__ == "__main__":
    # set HOST to 0.0.0.0 so a phone on the same Wi-Fi can reach this server
    host = os.environ.get("HOST", "127.0.0.1")
    app.run(host=host, port=8000, debug=True)

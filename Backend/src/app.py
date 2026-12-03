import json
import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, request

import api_v1
from assistant_api import chat
from db import db, Dish
from dining import menu_sync_status
from seed import seed_database

instance = Path(os.environ.get("CAMPUSMACROS_INSTANCE_PATH") or Path(__file__).resolve().parent / "instance")
app = Flask(__name__, instance_path=str(instance.resolve()))
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///campusmacros.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config.update(
    SECRET_KEY=os.environ.get("CAMPUSMACROS_SESSION_SECRET"),
    SESSION_COOKIE_NAME="campusmacros_session",
    SESSION_COOKIE_SECURE=os.environ.get("CAMPUSMACROS_LOCAL_HTTP") != "1",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SIGNUP_CODE=os.environ.get("CAMPUSMACROS_SIGNUP_CODE"),
    MAX_CONTENT_LENGTH=128 * 1024,
)

db.init_app(app)
with app.app_context():
    db.create_all()
    seed_database()


# Generalized response formats
def success_response(data, code=200):
    return json.dumps(data), code


def failure_response(message, code=404):
    return json.dumps({"error": message}), code


@app.route("/api/dishes/", methods=["GET"])
def get_all_dishes():
    dishes = db.session.scalars(db.select(Dish)).all()

    return success_response({"dishes": [dish.serialize() for dish in dishes]})


@app.route("/api/dishes/<int:dish_id>/", methods=["GET"])
def get_dish_by_id(dish_id):
    dish = db.session.get(Dish, dish_id)

    if dish is None:
        return failure_response("Dish not found")

    return success_response(dish.serialize())


@app.before_request
def check_write_origin():
    origin = request.headers.get("Origin")
    if request.method in ("POST", "DELETE") and origin:
        expected = os.environ.get("CAMPUSMACROS_ORIGIN") or request.host_url.rstrip("/")
        if origin != expected:
            return api_v1.error("Use the CampusMacros app to make that request.", 403)


@app.after_request
def prevent_private_response_caching(response):
    if request.path.startswith(("/v1/auth/", "/v1/meal-plans", "/v1/chat", "/api/mealplans")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/v1/auth/register", methods=["POST"])
def register():
    return api_v1.authenticate(register=True)


@app.route("/v1/auth/login", methods=["POST"])
def login():
    return api_v1.authenticate()


@app.route("/v1/auth/session", methods=["GET", "DELETE"])
def account_session():
    if request.method == "DELETE":
        return api_v1.sign_out()
    return api_v1.account_session()


@app.route("/v1/status", methods=["GET"])
def dining_status():
    return menu_sync_status()


@app.route("/api/mealplans/", methods=["GET"])
def get_all_mealplans():
    return api_v1.meal_plans(legacy=True)


@app.route("/api/mealplans/<int:plan_id>/", methods=["GET"])
def get_mealplan_by_id(plan_id):
    return api_v1.meal_plan(plan_id, legacy=True)


@app.route("/api/mealplans/", methods=["POST"])
def create_mealplan():
    return api_v1.save_or_generate_plan(legacy=True)


@app.route("/api/mealplans/<int:plan_id>/", methods=["DELETE"])
def delete_mealplan(plan_id):
    return api_v1.delete_meal_plan(plan_id)


@app.route("/v1/halls", methods=["GET"])
def get_dining_halls():
    return api_v1.halls()


@app.route("/v1/halls/<hall_id>/menu", methods=["GET"])
def get_hall_menu(hall_id):
    return api_v1.hall_menu(hall_id)


@app.route("/v1/meal-plans", methods=["GET"])
def get_saved_plans():
    return api_v1.meal_plans()


@app.route("/v1/meal-plans/<int:plan_id>", methods=["GET"])
def get_saved_plan(plan_id):
    return api_v1.meal_plan(plan_id)


@app.route("/v1/meal-plans", methods=["POST"])
def save_meal_plan():
    return api_v1.save_or_generate_plan()


@app.route("/v1/meal-plans/<int:plan_id>", methods=["DELETE"])
def delete_saved_plan(plan_id):
    return delete_mealplan(plan_id)


@app.route("/v1/chat", methods=["POST"])
def dining_assistant():
    """Handle a dining assistant message through the chat API."""
    return chat()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)

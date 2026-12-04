# database models and the helper that totals a plate of food

import time

from flask_sqlalchemy import SQLAlchemy

from utils import clock_time

db = SQLAlchemy()

MACROS = ("calories", "protein", "carbs", "fat")


class User(db.Model):
    # an account that has login sessions and saved meal plans

    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String, nullable=False, unique=True)
    password_digest = db.Column(db.String, nullable=False)
    chat_minute = db.Column(db.Integer, nullable=False, default=0)
    chat_count = db.Column(db.Integer, nullable=False, default=0)
    sessions = db.relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    meal_plans = db.relationship("MealPlan", back_populates="user", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        self.username = kwargs.get("username")
        self.password_digest = kwargs.get("password_digest")

    def serialize(self):
        # returns the user's id and username
        return {"id": self.id, "username": self.username}


class UserSession(db.Model):
    # a login on one device that belongs to a user
    # the app sends session_token with each request and trades refresh_token for new tokens when it expires

    __tablename__ = "user_sessions"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    session_token = db.Column(db.String, nullable=False, unique=True)
    refresh_token = db.Column(db.String, nullable=False, unique=True)
    expires_at = db.Column(db.Integer, nullable=False)  # Unix time in seconds
    user = db.relationship("User", back_populates="sessions")

    def __init__(self, **kwargs):
        self.user_id = kwargs.get("user_id")
        self.session_token = kwargs.get("session_token")
        self.refresh_token = kwargs.get("refresh_token")
        self.expires_at = kwargs.get("expires_at")

    def serialize(self):
        # returns the session's tokens and when it expires
        return {
            "session_token": self.session_token,
            "session_expiration": self.expires_at,
            "refresh_token": self.refresh_token,
        }


class DiningHall(db.Model):
    # a Cornell dining hall that has menus, where the id is the hall's cornellId in the Eatery API

    __tablename__ = "dining_halls"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    campus_area = db.Column(db.String, nullable=False)  # "north", "west" or "central"
    location = db.Column(db.String, nullable=False)
    menus = db.relationship("Menu", back_populates="hall", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        self.id = kwargs.get("id")
        self.name = kwargs.get("name")
        self.campus_area = kwargs.get("campus_area")
        self.location = kwargs.get("location")

    def serialize(self, date):
        # returns the hall, its hours on the given date, and whether it's open right now
        now = time.time()
        menus = sorted((menu for menu in self.menus if menu.date == date), key=lambda menu: menu.start_time)
        hours = [f"{clock_time(menu.start_time)}–{clock_time(menu.end_time)}" for menu in menus]
        return {
            "id": self.id,
            "name": self.name,
            "campus_area": self.campus_area,
            "location": self.location,
            "open_now": any(menu.start_time <= now < menu.end_time for menu in self.menus),
            "hours_summary": ", ".join(hours) or "Closed",
        }


class Menu(db.Model):
    # one meal at one dining hall, like Morrison's dinner on 2026-12-03, that has menu items

    __tablename__ = "menus"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    hall_id = db.Column(db.Integer, db.ForeignKey("dining_halls.id"), nullable=False, index=True)
    date = db.Column(db.String, nullable=False, index=True)  # YYYY-MM-DD in Ithaca
    meal = db.Column(db.String, nullable=False)  # "breakfast", "lunch" or "dinner"
    start_time = db.Column(db.Integer, nullable=False)  # Unix time in seconds
    end_time = db.Column(db.Integer, nullable=False)
    hall = db.relationship("DiningHall", back_populates="menus")
    items = db.relationship("MenuItem", back_populates="menu", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        self.hall_id = kwargs.get("hall_id")
        self.date = kwargs.get("date")
        self.meal = kwargs.get("meal")
        self.start_time = kwargs.get("start_time")
        self.end_time = kwargs.get("end_time")


class MenuItem(db.Model):
    # a food served at a station during one menu, where many menu items can point to the same food

    __tablename__ = "menu_items"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id"), nullable=False, index=True)
    food_id = db.Column(db.Integer, db.ForeignKey("foods.id"), nullable=False, index=True)
    station = db.Column(db.String, nullable=False)
    menu = db.relationship("Menu", back_populates="items")
    food = db.relationship("Food", back_populates="menu_items")

    def __init__(self, **kwargs):
        self.menu_id = kwargs.get("menu_id")
        self.food_id = kwargs.get("food_id")
        self.station = kwargs.get("station")

    def serialize(self):
        # returns the food and the station it's served at
        data = self.food.serialize()
        data["station"] = self.station
        return data


class Food(db.Model):
    # a food and its nutrition, which is also the nutrition cache so each food is looked up only once

    __tablename__ = "foods"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String, nullable=False)
    key = db.Column(db.String, nullable=False, unique=True)  # see nutrition.food_key
    serving = db.Column(db.String)
    calories = db.Column(db.Float)
    protein = db.Column(db.Float)
    carbs = db.Column(db.Float)
    fat = db.Column(db.Float)
    source = db.Column(db.String)  # "usda" or "ai"
    source_name = db.Column(db.String)
    checked = db.Column(db.Boolean, nullable=False, default=False)  # True once searched, even if nothing was found
    menu_items = db.relationship("MenuItem", back_populates="food")

    def __init__(self, **kwargs):
        self.name = kwargs.get("name")
        self.key = kwargs.get("key")

    def macros(self, servings=1):
        # returns the calories and macros for the given servings, or None if there's no data
        if self.calories is None:
            return None
        return {macro: round(getattr(self, macro) * servings, 1) for macro in MACROS}

    def serialize(self):
        # returns the food and its nutrition
        return {
            "id": self.id,
            "name": self.name,
            "serving_description": self.serving,
            "macros": self.macros(),
            "source": self.source,
            "source_name": self.source_name,
        }


class MealPlan(db.Model):
    # a meal a user saved, made of meal plan items, where each user's plan names are unique

    __tablename__ = "meal_plans"
    __table_args__ = (db.UniqueConstraint("user_id", "name"),)
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String, nullable=False)
    date = db.Column(db.String, nullable=False)
    user = db.relationship("User", back_populates="meal_plans")
    items = db.relationship("MealPlanItem", back_populates="meal_plan", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        self.user_id = kwargs.get("user_id")
        self.name = kwargs.get("name")
        self.date = kwargs.get("date")

    def serialize(self):
        # returns the meal plan with its foods and totals
        data = describe_plate([(item.food, item.servings) for item in self.items])
        data["id"] = self.id
        data["name"] = self.name
        data["date"] = self.date
        return data


class MealPlanItem(db.Model):
    # the servings of one food in a meal plan, which links meal plans and foods many-to-many

    __tablename__ = "meal_plan_items"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    meal_plan_id = db.Column(db.Integer, db.ForeignKey("meal_plans.id"), nullable=False, index=True)
    food_id = db.Column(db.Integer, db.ForeignKey("foods.id"), nullable=False, index=True)
    servings = db.Column(db.Float, nullable=False)
    meal_plan = db.relationship("MealPlan", back_populates="items")
    food = db.relationship("Food")

    def __init__(self, **kwargs):
        self.food_id = kwargs.get("food_id")
        self.servings = kwargs.get("servings")


def describe_plate(foods_and_servings):
    # returns (food, servings) pairs as the JSON shared by saved meal plans and the chatbot's suggestions
    items = []
    totals = {macro: 0 for macro in MACROS}
    for food, servings in foods_and_servings:
        macros = food.macros(servings)
        items.append({
            "food_id": food.id,
            "name": food.name,
            "servings": servings,
            "serving_description": food.serving,
            "macros": macros,
        })
        if macros is not None:
            for macro in MACROS:
                totals[macro] += macros[macro]
    return {"items": items, "totals": {macro: round(value) for macro, value in totals.items()}}

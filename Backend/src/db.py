from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

list_entry = db.Table(
    "list_association",
    db.Model.metadata,
    db.Column("mealplan_id", db.Integer, db.ForeignKey("mealplans.id"), primary_key=True),
    db.Column("menuitem_id", db.Integer, db.ForeignKey("menuitems.id"), primary_key=True)
)

class DiningHall(db.Model):
    """
    DiningHall model (Table)
    Has a one-to-many relationship with Menu
    """

    __tablename__ = "dininghalls"
    id = db.Column(db.Integer, primary_key = True, autoincrement=True)
    eatery_id = db.Column(db.Integer) #To be finished once Menu is done
    name = db.Column(db.String, nullable = False)
    location = db.Column(db.String, nullable = False)
    menus = db.relationship("Menu", back_populates="dininghall", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        """
        Initializes DiningHall Object
        """
        self.name = kwargs.get("name", "")
        self.location = kwargs.get("location", "")
        self. eatery_id = kwargs.get("eatery_id", 0)

    def serialize(self):
        """
        Prepare object to be sent to user
        """

        return {
            "id": self.id,
            "name": self.name,
            "location": self.location,
            "menus": [m.simple_serialize() for m in self.menus],
        }

    def simple_serialize(self):
        return {
            "id": self.id,
            "eatery_id": self.eatery_id,
            "name": self.name,
            "location": self.location,
        }

class Menu(db.Model):
    """
    Menu model (Table)
    Has a one-to-many relationship with Dining Hall
    Has a one-to-many relationship with Menu Item
    """
    
    __tablename__ = "menus"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    hall_id = db.Column(db.Integer, db.ForeignKey("dininghalls.id"), nullable = False)
    #What purpose is service date and meal_period?
    service_date = db.Column(db.String, nullable = False)
    meal_period = db.Column(db.String, nullable = False)
    starts_at = db.Column(db.String, nullable = False)
    ends_at = db.Column(db.String, nullable = False)

    menuitems = db.relationship("Menuitem", back_populates="menu", cascade="all, delete-orphan")
    dininghall = db.relationship("DiningHall", back_populates="menus")

    def __init__(self, **kwargs):
        """
        Initializes a Menu Object
        """
        self.hall_id = kwargs.get("hall_id", 0)
        self.service_date = kwargs.get("service_date", "")
        self.meal_period = kwargs.get("meal_period", "")
        self.starts_at = kwargs.get("starts_at", "")
        self.ends_at = kwargs.get("ends_at", "")

    def serialize(self):
        """
        Prepares object to be sent to user
        """
        return {

            "id": self.id,
            "service_date": self.service_date,
            "meal_period": self.meal_period,
            "starts_at": self.starts_at,
            "ends_at": self.ends_at,
            "menuitems": [mi.simple_serialize() for mi in self.menuitems],
            "dininghall": self.dininghall.simple_serialize(),
        }

    def simple_serialize(self):
        return {
            "id": self.id,
            "hall_id": self.hall_id,
            "service_date": self.service_date,
            "meal_period": self.meal_period,
            "starts_at": self.starts_at,
            "ends_at": self.ends_at,
        }
        

class Mealplan(db.Model):
    """
    Mealplan model (Table)
    Has a many-to-many relationship with menuitems
    """

    __tablename__ = "mealplans"
    id = db.Column(db.Integer, primary_key = True, autoincrement=True)
    description = db.Column(db.String, nullable = False)
    name = db.Column(db.String, nullable = False, unique = True)
    #Prompt & Snapshot go here
    menuitems = db.relationship("Menuitem", secondary=list_entry, back_populates="mealplans",)

    def __init__(self, **kwargs):
        """
        Initializes a Mealplan Object
        """
        self.name = kwargs.get("name", "")
        self.description = kwargs.get("description", "")

    def serialize(self):
        """
        Prepare object to be sent to user
        """

        return {

            "id": self.id,
            "name": self.name,
            "description": self.description,
            "menuitems": [a.simple_serialize() for a in self.menuitems],
        }

    def simple_serialize(self):
        return {"id": self.id, "name": self.name, "description": self.description, }

class Menuitem(db.Model):
    """
    Menuitem model (Table)
    Has a many-to-many relationship with Mealplan
    Has a one-to-many relationship with Dish
    """

    __tablename__ = "menuitems"
    id = db.Column(db.Integer, primary_key = True, autoincrement = True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id"), nullable = False) #Need to implement Menu first 
    dish_id = db.Column(db.Integer, db.ForeignKey("dishes.id"), nullable = False)
    menu = db.relationship("Menu", back_populates="menuitems")
    dish = db.relationship("Dish", back_populates="menuitems")
    #Unclear on Station parameter. String?
    mealplans = db.relationship("Mealplan",secondary=list_entry, back_populates="menuitems")

    def __init__(self, **kwargs):
        """
        Initializes a Menuitem Object
        """
        self.menu_id = kwargs.get("menu_id")
        self.dish_id = kwargs.get("dish_id")
        #Initialize station here

    def serialize(self):
        """
        Serialize a Menuitem Object
        """
        return {
            "id": self.id,
            "menu_id": self.menu_id,
            "dish": self.dish.simple_serialize(),
            "mealplans": [a.simple_serialize() for a in self.mealplans],
        }

    def simple_serialize(self):
        """
        Serialize a Menuitem Object
        """

        return {
            "id": self.id,
            "menu_id": self.menu_id,
            "dish_id": self.dish_id,
        }


class Dish(db.Model):
    """
    dish model (Table)
    Has a one-to-many relationship with MenuItem
    """

    __tablename__ = "dishes"
    id = db.Column(db.Integer, primary_key = True, autoincrement=True)
    name = db.Column(db.String, nullable=False)
    description = db.Column(db.String, nullable = False)
    serving_description = db.Column(db.String, nullable = False)
    menuitems = db.relationship("Menuitem", back_populates="dish", cascade="all, delete-orphan")    
    # Nutrition facts per serving
    calories = db.Column(db.Float, nullable = False)
    protein = db.Column(db.Float, nullable = False)
    carbs = db.Column(db.Float, nullable = False)
    fat = db.Column(db.Float, nullable = False)


    def __init__(self, **kwargs):
        """
        Initializes a dish Object
        """
        self.name = kwargs.get("name", "")
        self.description = kwargs.get("description", "")
        self.serving_description = kwargs.get("serving_description", "")
        self.calories = kwargs.get("calories", 0)
        self.protein = kwargs.get("protein", 0)
        self.carbs = kwargs.get("carbs", 0)
        self.fat = kwargs.get("fat", 0)
        
    def serialize(self):
        """
        Serialize a dish Object
        """
        data = self.simple_serialize()
        data["menuitems"] = [fl.simple_serialize() for fl in self.menuitems]
        return data
        

    def simple_serialize(self):
        """
        Serialize a dish Object
        """

        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "serving_description": self.serving_description,
            "calories": self.calories,
            "protein": self.protein,
            "carbs": self.carbs,
            "fat": self.fat,
        }
import time

from flask_sqlalchemy import SQLAlchemy

from utils import clock_time

db = SQLAlchemy()

MACROS = ("calories", "protein", "carbs", "fat")


class User(db.Model):
    """
    User model
    Has a one-to-many relationship with UserSession and MealPlan
    """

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
        return {"id": self.id, "username": self.username}


class UserSession(db.Model):
    """
    A login on one device. The app sends `session_token` with each request
    and trades `refresh_token` for new tokens when the session expires.
    """

    __tablename__ = "user_sessions"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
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
        return {
            "session_token": self.session_token,
            "session_expiration": self.expires_at,
            "refresh_token": self.refresh_token,
        }


class DiningHall(db.Model):
    """
    DiningHall model
    The id is the hall's `cornellId` in the Eatery API.
    Has a one-to-many relationship with Menu
    """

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
        """Describes the hall's hours on `date` and whether it is open right now."""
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
    """
    One meal at one dining hall, such as Morrison's dinner on 2026-12-03.
    Has a one-to-many relationship with MenuItem
    """

    __tablename__ = "menus"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    hall_id = db.Column(db.Integer, db.ForeignKey("dining_halls.id"), nullable=False)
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
    """
    A food served at a station during one Menu.
    Many menu items can point to the same Food.
    """

    __tablename__ = "menu_items"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    menu_id = db.Column(db.Integer, db.ForeignKey("menus.id"), nullable=False)
    food_id = db.Column(db.Integer, db.ForeignKey("foods.id"), nullable=False)
    station = db.Column(db.String, nullable=False)
    menu = db.relationship("Menu", back_populates="items")
    food = db.relationship("Food", back_populates="menu_items")

    def __init__(self, **kwargs):
        self.menu_id = kwargs.get("menu_id")
        self.food_id = kwargs.get("food_id")
        self.station = kwargs.get("station")

    def serialize(self):
        data = self.food.serialize()
        data["station"] = self.station
        return data


class Food(db.Model):
    """
    Food model, which doubles as our nutrition cache.
    Every food is looked up once (USDA first, then a Gemini web search) and saved here.
    """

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
    # True once we have searched, even if nothing was found, so we don't search again.
    checked = db.Column(db.Boolean, nullable=False, default=False)
    menu_items = db.relationship("MenuItem", back_populates="food")

    def __init__(self, **kwargs):
        self.name = kwargs.get("name")
        self.key = kwargs.get("key")

    def macros(self, servings=1):
        """Returns calories and macros for `servings` servings, or None if we have no data."""
        if self.calories is None:
            return None
        return {macro: round(getattr(self, macro) * servings, 1) for macro in MACROS}

    def serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "serving_description": self.serving,
            "macros": self.macros(),
            "source": self.source,
            "source_name": self.source_name,
        }


class MealPlan(db.Model):
    """
    A meal a user saved.
    Belongs to a User and has a one-to-many relationship with MealPlanItem
    """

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
        data = describe_plate([(item.food, item.servings) for item in self.items])
        data["id"] = self.id
        data["name"] = self.name
        data["date"] = self.date
        return data


class MealPlanItem(db.Model):
    """
    Association object between MealPlan and Food that also stores the number of servings.
    """

    __tablename__ = "meal_plan_items"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    meal_plan_id = db.Column(db.Integer, db.ForeignKey("meal_plans.id"), nullable=False)
    food_id = db.Column(db.Integer, db.ForeignKey("foods.id"), nullable=False)
    servings = db.Column(db.Float, nullable=False)
    meal_plan = db.relationship("MealPlan", back_populates="items")
    food = db.relationship("Food")

    def __init__(self, **kwargs):
        self.food_id = kwargs.get("food_id")
        self.servings = kwargs.get("servings")


def describe_plate(foods_and_servings):
    """
    Turns a list of (food, servings) pairs into the JSON shape shared by
    saved meal plans and the plans the chatbot suggests.
    """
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

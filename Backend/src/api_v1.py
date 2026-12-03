"""The Swift client's dining menu and saved plate API."""

import json
import re
from hmac import compare_digest
from uuid import uuid4

from flask import current_app, jsonify, request, session
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from db import Account, DiningHall, Mealplan, Menuitem, PlanOwner, db
from dining import clock_label, dish_payload, ithaca_now, live_halls, menu_day, menu_items
from llm_common import GOALS
from planner import PLANNING_PERIODS, PORTIONS, choose_plan, snapshot


def error(message, status=400):
    return jsonify(error=message), status


def current_account():
    account_id = session.get("account_id")
    if account_id is None:
        return None
    return db.session.get(Account, account_id)


def account_session():
    account = current_account()
    return jsonify(account={"id": account.id, "name": account.name} if account else None)


def sign_out():
    if current_app.secret_key:
        session.clear()
    return jsonify(account=None)


def authenticate(register=False):
    if not current_app.secret_key:
        return error("CampusMacros sign-in is unavailable on this server.", 503)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("Send a name and passphrase.")
    name = body.get("name")
    password = body.get("password")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
        return error("Use an account name with 1–40 characters.")
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        return error("Use a passphrase with 8–128 characters.")
    name = name.strip()
    login_name = name.casefold()
    if register:
        signup_code = current_app.config.get("SIGNUP_CODE")
        provided = body.get("signup_code")
        if signup_code and (not isinstance(provided, str) or not compare_digest(
            provided.encode("utf-8"), signup_code.encode("utf-8")
        )):
            return error("Enter the CampusMacros signup code.", 403)
        account = Account(name=name, login_name=login_name,
                          password_hash=generate_password_hash(password, method="pbkdf2:sha256:600000"))
        db.session.add(account)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return error("That name is already registered.", 409)
    else:
        account = Account.query.filter_by(login_name=login_name).first()
        if account is None or not check_password_hash(account.password_hash, password):
            return error("The account name or passphrase is incorrect.", 401)
    session.clear()
    session["account_id"] = account.id
    session.permanent = True
    return jsonify(account={"id": account.id, "name": account.name}), 201 if register else 200


def halls():
    try:
        day = menu_day(request.args.get("date"))
    except ValueError:
        return error("Use YYYY-MM-DD for the service date.")
    now = ithaca_now()
    today = now.date().isoformat()
    timestamp = now.timestamp()
    result = []
    for hall in live_halls():
        dates = set()
        windows = set()
        active = None
        for menu in hall.menus:
            if not menu.published:
                continue
            dates.add(menu.service_date)
            if menu.starts_at is None or menu.ends_at is None:
                continue
            if menu.service_date == day:
                windows.add((menu.starts_at, menu.ends_at))
            if day == today and active is None and menu.starts_at <= timestamp < menu.ends_at:
                active = menu
        hours = [f"{clock_label(start)}–{clock_label(end)}" for start, end in sorted(windows)]
        result.append({
            "id": hall.eatery_id, "name": hall.name, "location": hall.location or "",
            "open_now": active is not None,
            "hours_summary": " · ".join(hours) or "No hours listed for this date",
            "available_dates": sorted(dates),
            "active_meal": active.meal_period if active else None,
            "active_date": active.service_date if active else None,
        })
    return jsonify(result)


def hall_menu(hall_id):
    period = request.args.get("meal", "lunch")
    if period not in PLANNING_PERIODS:
        return error("Choose breakfast, lunch, or dinner.")
    try:
        day = menu_day(request.args.get("date"))
    except ValueError:
        return error("Use YYYY-MM-DD for the service date.")
    hall = DiningHall.query.filter_by(eatery_id=hall_id).first()
    if hall is None or hall.eatery_id.lower().startswith("sample-"):
        return error("Dining hall not found.", 404)
    dishes = []
    for menu in hall.menus:
        if menu.published and menu.service_date == day and menu.meal_period == period:
            for item in menu_items(menu):
                dishes.append(dish_payload(item))
    return jsonify(hall_id=hall_id, date=day, meal=period, dishes=dishes)


def plan_payload(plan):
    # Older manually saved plans contain links but no portion snapshot.
    if plan.snapshot:
        data = json.loads(plan.snapshot)
    else:
        data = snapshot([(item, 1.0) for item in plan.menuitems], None)
    data["id"] = plan.id
    data["name"] = plan.owner.name
    data["description"] = plan.description
    data["goals"] = json.loads(plan.goals) if plan.goals else None
    data["prompt"] = plan.prompt
    return data


def owned_plans(account):
    return Mealplan.query.join(PlanOwner).filter(PlanOwner.account_id == account.id)


def meal_plans(legacy=False):
    account = current_account()
    if account is None:
        return error("Sign in to access saved plans.", 401)
    plans = owned_plans(account).order_by(Mealplan.id.desc()).all()
    if legacy:
        entries = []
        for plan in plans:
            entry = plan.serialize()
            entry["name"] = plan.owner.name
            entries.append(entry)
        return jsonify(mealplans=entries)
    return jsonify([plan_payload(plan) for plan in plans])


def meal_plan(plan_id, legacy=False):
    account = current_account()
    if account is None:
        return error("Sign in to access saved plans.", 401)
    plan = owned_plans(account).filter(Mealplan.id == plan_id).first()
    if plan is None:
        return error("Meal plan not found.", 404)
    if legacy:
        entry = plan.serialize()
        entry["name"] = plan.owner.name
        return jsonify(entry)
    return jsonify(plan_payload(plan))


def delete_meal_plan(plan_id):
    account = current_account()
    if account is None:
        return error("Sign in to access saved plans.", 401)
    plan = owned_plans(account).filter(Mealplan.id == plan_id).first()
    if plan is None:
        return error("Meal plan not found.", 404)
    db.session.delete(plan)
    db.session.commit()
    return jsonify(message="Meal plan deleted successfully")


PLAN_DRAFT_SECONDS = 3600


def draft_signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="campusmacros-plan-draft")


def sign_plan_draft(plan, account_id, message):
    return draft_signer().dumps({"account_id": account_id, "plan": plan, "prompt": message})


def menu_item_id(value):
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,18}", value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError("Each plate item needs a valid menu item ID.")
    return value


def saved_goals(values):
    if values is None:
        return None
    if not isinstance(values, dict):
        raise ValueError("Send numeric meal goals.")
    goals = {}
    for field in GOALS:
        if field not in values:
            continue
        amount = values[field]
        minimum = 1 if field in ("calorie_cap", "calorie_target") else 0
        if type(amount) not in (int, float) or not minimum <= amount <= 10000:
            raise ValueError("Use a positive calorie cap and nonnegative macro goals.")
        goals[field] = amount
    if "protein_maximum" in goals and goals["protein_maximum"] < goals.get("protein_minimum", 0):
        raise ValueError("Use an ordered protein range, such as 30–40 g.")
    return goals or None


def _available_menus(day, period, hall_id):
    menus = []
    timestamp = ithaca_now().timestamp()
    for hall in live_halls():
        if hall_id is not None and hall.eatery_id != hall_id:
            continue
        for menu in hall.menus:
            if not menu.published:
                continue
            if period == "now":
                if menu.starts_at is not None and menu.ends_at is not None:
                    if menu.starts_at <= timestamp < menu.ends_at:
                        menus.append(menu)
            elif menu.service_date == day and (period == "full_day" or menu.meal_period == period):
                menus.append(menu)
    return menus


def save_or_generate_plan(legacy=False):
    account = current_account()
    if account is None:
        return error("Sign in to access saved plans.", 401)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("Send a JSON object.")
    name = body.get("name")
    if name is not None and (not isinstance(name, str) or not name.strip() or len(name) > 120):
        return error("Use a name with 1–120 characters.")
    prompt = None

    if legacy:
        ids = body.get("menuitem_ids", [])
        if name is None or not isinstance(ids, list):
            return error("Provide a name and a list of menu item IDs.")
        body["items"] = [{"menu_item_id": item_id, "portion": 1} for item_id in ids]

    if "draft_token" in body:
        if "items" in body:
            return error("Save either a chat draft or a plate.")
        token = body["draft_token"]
        if not isinstance(token, str) or not 1 <= len(token) <= 32000:
            return error("Send a valid chat draft token.")
        try:
            signed = draft_signer().loads(token, max_age=PLAN_DRAFT_SECONDS)
        except BadData:
            return error("This draft is invalid or expired. Ask the assistant for a new draft.")
        if signed["account_id"] != account.id:
            return error("Chat draft not found.", 404)
        saved = signed["plan"]
        goals = saved.pop("goals", None)
        if body.get("include_prompt") is True:
            prompt = signed["prompt"]
        description = "Saved chat draft"
        items = [{"menu_item_id": row["dish"]["id"], "portion": row["portion"]} for row in saved["items"]]
    elif "items" in body:
        items = body["items"]
        if not isinstance(items, list):
            return error("Choose between 1 and 50 plate items.")
        try:
            goals = saved_goals(body.get("goals"))
            day = menu_day(body.get("date"))
        except (ValueError, TypeError):
            return error("Use YYYY-MM-DD for the date and numeric meal goals.")
        description = body.get("description", "Saved plate") if legacy else "Saved plate"
        if not isinstance(description, str):
            return error("Description must be a string.")
        saved = None
    else:
        try:
            day = menu_day(body.get("date"))
        except (ValueError, TypeError):
            return error("Use YYYY-MM-DD for the service date.")
        period = body.get("meal", "lunch")
        if period not in PLANNING_PERIODS + ("now", "full_day"):
            return error("Choose an available meal or a full-day plan.")
        try:
            goals = saved_goals(body)
        except ValueError as exc:
            return error(str(exc))
        if goals is None or ("calorie_cap" not in goals and "calorie_target" not in goals):
            return error("Use a positive calorie cap or target.")
        menus = _available_menus(day, period, body.get("hall_id"))
        plate = choose_plan(menus, goals, full_day=period == "full_day")
        if not plate:
            return error("No available combination with nutrition data meets those goals.", 422)
        saved = snapshot(plate, day)
        description = "Goal-based meal plan"
        items = None

    if items is not None:
        minimum = 0 if legacy else 1
        if not isinstance(items, list) or not minimum <= len(items) <= 50:
            return error(f"Choose between {minimum} and 50 plate items.")
        plate = []
        for entry in items:
            if not isinstance(entry, dict):
                return error("Each plate item needs a menu item ID.")
            try:
                item_id = menu_item_id(entry.get("menu_item_id"))
            except ValueError as exc:
                return error(str(exc))
            portion = entry.get("portion", 1)
            if type(portion) not in (float, int) or portion not in PORTIONS:
                return error("Choose a portion of ½, 1, 1½, or 2 servings.")
            item = db.session.get(Menuitem, item_id)
            if item is None:
                return error("Menu item not found.", 404)
            plate.append((item, portion))
        if saved is None:
            saved = snapshot(plate, day)

    name = name.strip() if name else f"{description} {uuid4().hex[:8]}"
    if PlanOwner.query.filter_by(account_id=account.id, name=name).first():
        return error("A plan already uses that name.", 409)
    plan = Mealplan(name=uuid4().hex, description=description, prompt=prompt,
                    goals=json.dumps(goals) if goals else None, snapshot=json.dumps(saved))
    plan.owner = PlanOwner(account_id=account.id, name=name)
    for item, _portion in plate:
        if item not in plan.menuitems:
            plan.menuitems.append(item)
    db.session.add(plan)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if PlanOwner.query.filter_by(account_id=account.id, name=name).first():
            return error("A plan already uses that name.", 409)
        raise
    if legacy:
        entry = plan.serialize()
        entry["name"] = plan.owner.name
        return jsonify(entry), 201
    return jsonify(plan_payload(plan)), 201

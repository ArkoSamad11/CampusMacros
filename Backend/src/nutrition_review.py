"""Prepare USDA-first nutrition and publish web estimates after review."""

import json
import time

from db import Dish, Menu, Menuitem, NutritionEstimate, NutritionReview, db
from dining import ithaca_now
from nutrition import _is_menu_category, lookup


class ReviewConflict(Exception):
    pass


def store_usda(dish, match):
    macros, fdc_id, name = match
    for macro, amount in macros.items():
        setattr(dish, macro, amount)
    dish.nutrition_source = "usda"
    dish.nutrition_source_url = f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients"
    dish.serving_description = f"100 g of USDA reference: {name}"


def next_dishes(limit=8):
    today = ithaca_now().date().isoformat()
    query = (Dish.query.join(Menuitem).join(Menu)
             .outerjoin(NutritionReview, NutritionReview.dish_id == Dish.id)
             .filter(Dish.catalog_key.isnot(None), db.or_(Dish.nutrition_source.is_(None), Dish.nutrition_source == "ai"),
                     Menu.published.is_(True), Menuitem.listed.is_(True),
                     Menu.service_date >= today, NutritionReview.dish_id.is_(None))
             .group_by(Dish.id).order_by(db.func.min(Menu.service_date), Dish.id))
    dishes = []
    for dish in query.all():
        if _is_menu_category(dish.name):
            continue
        dishes.append(dish)
        if len(dishes) == limit:
            break
    return dishes


def existing_web_estimate(dish):
    if dish.nutrition_source != "ai":
        return None
    estimate = db.session.get(NutritionEstimate, dish.id)
    weight, separator, name = dish.serving_description.partition(" g of web reference: ")
    if estimate is None or not separator or not dish.nutrition_source_url:
        return None
    try:
        return {"grams": float(weight), "reference": name, "source_url": dish.nutrition_source_url,
                "macros": json.loads(estimate.ranges)}
    except ValueError:
        return None


def prepare_dish(dish, usda_key, estimate_dish, model_key, client):
    now = int(time.time())
    estimate = existing_web_estimate(dish)
    if estimate is None:
        if not dish.usda_checked_at or dish.usda_checked_at < now - 7 * 86400:
            match = lookup(dish.name, usda_key, client)
            dish.usda_checked_at = now
            if match:
                store_usda(dish, match)
                db.session.commit()
                return "usda"
        # Keep the USDA miss even if the model provider fails later.
        db.session.commit()
        estimate = estimate_dish(model_key, dish.name)

    state = "pending" if estimate else "no_source"
    db.session.add(NutritionReview(dish_id=dish.id, state=state, created_at=now,
                                   estimate=json.dumps(estimate) if estimate else None))
    db.session.commit()
    return state


def pending_reviews():
    rows = (db.session.query(NutritionReview, Dish.name)
            .join(Dish, NutritionReview.dish_id == Dish.id)
            .filter(NutritionReview.state == "pending").order_by(NutritionReview.created_at).all())
    return [
        {"dish_id": review.dish_id, "name": name, "estimate": json.loads(review.estimate)}
        for review, name in rows
    ]


def decide_estimate(dish_id, decision):
    if decision not in ("approved", "rejected"):
        raise ValueError("Choose Approve or Reject.")
    pending = NutritionReview.query.filter_by(dish_id=dish_id, state="pending")
    review = pending.first()
    if review is None:
        raise ReviewConflict("This estimate is no longer waiting for review.")
    values = {"state": decision, "reviewed_at": int(time.time())}
    updated = pending.update(values)
    if updated != 1:
        db.session.rollback()
        raise ReviewConflict("This estimate is no longer waiting for review.")

    dish = db.session.get(Dish, dish_id)
    if decision == "approved" and dish.nutrition_source != "usda":
        estimate = json.loads(review.estimate)
        for macro, bounds in estimate["macros"].items():
            setattr(dish, macro, round((bounds["low"] + bounds["high"]) / 2, 2))
        dish.nutrition_source = "ai"
        dish.nutrition_source_url = estimate["source_url"]
        dish.serving_description = f'{estimate["grams"]:g} g of web reference: {estimate["reference"]}'
        saved = db.session.get(NutritionEstimate, dish.id)
        if saved is None:
            saved = NutritionEstimate(dish_id=dish.id)
            db.session.add(saved)
        saved.ranges = json.dumps(estimate["macros"])
    db.session.commit()

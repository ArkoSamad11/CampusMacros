"""Prepare USDA-first nutrition and publish web estimates after review."""

import json
import time
from urllib.parse import urlsplit

from db import Dish, Menu, Menuitem, NutritionEstimate, NutritionReview, db
from dining import ithaca_now
from nutrition import _is_menu_category, _matching_words, lookup, store_usda, valid


class ReviewConflict(Exception):
    pass


RETRY_SECONDS = 7 * 86400
AGREEMENT_FLOORS = {"calories": 12, "protein": 0.6, "carbs": 1.5, "fat": 0.6}


def compare_references(sources):
    if len(sources) != 2:
        raise ValueError("Enter two independently researched sources.")
    publishers = set()
    hosts = set()
    scaled = []
    for source in sources:
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname or not source["publisher"].strip():
            raise ValueError("Provide an HTTPS source URL and publisher.")
        publishers.add(source["publisher"].strip().casefold())
        hosts.add(url.hostname.removeprefix("www."))
        grams = source["grams"]
        if not valid(grams) or grams == 0:
            raise ValueError("Provide the source's serving weight in grams.")
        values = {}
        for macro in AGREEMENT_FLOORS:
            amount = source["macros"][macro]
            if not valid(amount):
                raise ValueError("Provide nonnegative calories, protein, carbs, and fat.")
            values[macro] = amount * 100 / grams
        if values["calories"] > 900 or sum(values[name] for name in ("protein", "carbs", "fat")) > 102:
            raise ValueError("The nutrition exceeds the weight or energy of a 100 g serving.")
        scaled.append(values)
    if len(publishers) != 2 or len(hosts) != 2:
        raise ValueError("Both references must come from independent publishers.")

    ranges = {}
    for macro, floor in AGREEMENT_FLOORS.items():
        low, high = sorted(source[macro] for source in scaled)
        tolerance = max(floor, 0.20 * (low + high) / 2)
        if high - low > tolerance:
            return None
        ranges[macro] = {"low": round(low, 1), "high": round(high, 1)}
    return ranges


def confirm_references(entries):
    confirmed = {}
    disagreed = []
    for entry in entries:
        name = entry["dish"]
        if _is_menu_category(name):
            continue
        sources = entry["sources"]
        ranges = compare_references(sources)
        if ranges is None:
            disagreed.append(name)
            continue
        confirmed[_matching_words(name)] = {
            "grams": 100, "reference": "cross-checked reference foods",
            "source_url": sources[0]["url"], "sources": sources, "macros": ranges,
        }

    candidates = Dish.query.filter(
        Dish.catalog_key.isnot(None),
        db.or_(Dish.nutrition_source.is_(None), Dish.nutrition_source.in_(("usda", "reference"))),
    )
    saved = 0
    newly_covered = 0
    now = int(time.time())
    for dish in candidates:
        estimate = confirmed.get(_matching_words(dish.name))
        if estimate is None:
            continue
        review = db.session.get(NutritionReview, dish.id)
        estimate_json = json.dumps(estimate, sort_keys=True)
        if dish.nutrition_source == "reference" and review is not None and review.estimate == estimate_json:
            continue
        if review is None:
            review = NutritionReview(dish_id=dish.id, created_at=now)
            db.session.add(review)
        review.state = "approved"
        review.reviewed_at = now
        review.estimate = estimate_json
        if dish.nutrition_source is None:
            newly_covered += 1
        _save_approved_estimate(dish, estimate, source="reference")
        saved += 1
    db.session.commit()
    return {"saved": saved, "new": newly_covered, "disagreed": disagreed}


def confirmed_sources(dish_id):
    review = db.session.get(NutritionReview, dish_id)
    if review is None or review.state != "approved":
        return []
    return json.loads(review.estimate or "{}").get("sources", [])


def next_dishes(limit=8, usda_only=False):
    today = ithaca_now().date().isoformat()
    retry_after = int(time.time()) - RETRY_SECONDS
    query = Dish.query.join(Menuitem).join(Menu)
    query = query.outerjoin(NutritionReview, NutritionReview.dish_id == Dish.id)
    query = query.filter(
        Dish.catalog_key.isnot(None),
        db.or_(Dish.nutrition_source.is_(None), Dish.nutrition_source == "ai"),
        Menu.published.is_(True),
        Menuitem.listed.is_(True),
        Menu.service_date >= today,
        db.or_(
            NutritionReview.dish_id.is_(None),
            db.and_(NutritionReview.state == "no_source", NutritionReview.created_at < retry_after),
        ),
    )
    if usda_only:
        query = query.filter(db.or_(Dish.usda_checked_at.is_(None), Dish.usda_checked_at < retry_after))
    query = query.group_by(Dish.id).order_by(db.func.min(Menu.service_date), Dish.id)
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
    review = db.session.get(NutritionReview, dish.id)
    if review is not None and review.state != "no_source":
        return review.state
    estimate = existing_web_estimate(dish)
    if estimate is None:
        if not dish.usda_checked_at or dish.usda_checked_at < now - RETRY_SECONDS:
            match = lookup(dish.name, usda_key, client)
            dish.usda_checked_at = now
            if match:
                store_usda(dish, match)
                db.session.commit()
                return "usda"
        # Keep the USDA miss even if the model provider fails later.
        db.session.commit()
        if estimate_dish is None:
            return "unmatched"
        estimate = estimate_dish(model_key, dish.name)

    return store_proposal(dish, estimate, now)


def store_proposal(dish, estimate, now):
    review = db.session.get(NutritionReview, dish.id)
    if review is not None and review.state != "no_source":
        return review.state
    state = "no_source"
    estimate_json = None
    if estimate:
        state = "pending"
        estimate_json = json.dumps(estimate)
    if review is None:
        review = NutritionReview(dish_id=dish.id)
        db.session.add(review)
    review.state = state
    review.created_at = now
    review.estimate = estimate_json
    db.session.commit()
    return state


def pending_reviews():
    query = db.session.query(NutritionReview, Dish.name)
    query = query.join(Dish, NutritionReview.dish_id == Dish.id)
    query = query.filter(NutritionReview.state == "pending")
    query = query.filter(db.or_(Dish.nutrition_source.is_(None), Dish.nutrition_source != "usda"))
    rows = query.order_by(NutritionReview.created_at).all()

    pending = []
    for review, name in rows:
        pending.append({
            "dish_id": review.dish_id,
            "name": name,
            "estimate": json.loads(review.estimate),
        })
    return pending


def _save_approved_estimate(dish, estimate, source="ai"):
    for macro, bounds in estimate["macros"].items():
        midpoint = (bounds["low"] + bounds["high"]) / 2
        setattr(dish, macro, round(midpoint, 2))
    dish.nutrition_source = source
    dish.nutrition_source_url = estimate["source_url"]
    if source == "reference":
        dish.serving_description = f'{estimate["grams"]:g} g, estimate from two matching references'
    else:
        dish.serving_description = f'{estimate["grams"]:g} g of web reference: {estimate["reference"]}'

    saved = db.session.get(NutritionEstimate, dish.id)
    if saved is None:
        saved = NutritionEstimate(dish_id=dish.id)
        db.session.add(saved)
    saved.ranges = json.dumps(estimate["macros"])


def decide_estimate(dish_id, decision):
    if decision not in ("approved", "rejected"):
        raise ValueError("Choose Approve or Reject.")
    pending = NutritionReview.query.filter_by(dish_id=dish_id, state="pending")
    review = pending.first()
    if review is None:
        raise ReviewConflict("This estimate is no longer waiting for review.")
    values = {"state": decision, "reviewed_at": int(time.time())}
    # Update only while pending so two reviewers cannot decide the same proposal.
    updated = pending.update(values)
    if updated != 1:
        db.session.rollback()
        raise ReviewConflict("This estimate is no longer waiting for review.")

    dish = db.session.get(Dish, dish_id)
    if decision == "approved" and dish.nutrition_source != "usda":
        _save_approved_estimate(dish, json.loads(review.estimate))
    db.session.commit()

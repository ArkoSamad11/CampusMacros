"""Server-side dining assistant using Eatery menus and the existing meal planner."""

import os
import re
from urllib.parse import urlsplit

from api_v1 import _available_menus
from dining import clock_label, dish_payload, ithaca_now, live_halls, menu_day, menu_items
from llm_common import GOALS, ProviderError
from nutrition import _is_menu_category, _matching_words
from planner import PLANNING_PERIODS, choose_plan, snapshot
import gemini_client
import openai_client


meal_choices = PLANNING_PERIODS + ("now", "full_day")


def llm_provider():
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    provider = os.environ.get("CAMPUSMACROS_LLM_PROVIDER")
    if provider is None:
        provider = "gemini" if gemini_key or gemini_client.vertex_configured() else "openai"
    if provider == "gemini":
        if gemini_key or gemini_client.vertex_configured():
            return gemini_client, gemini_key or None
    elif provider == "openai":
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        if key:
            return openai_client, key
    raise ProviderError("The dining assistant is unavailable because its server provider is not configured.")


def cleaned_goals(raw):
    if not isinstance(raw, dict):
        raise ValueError("Provide numeric meal goals.")
    goals = {"calorie_cap": 700, "protein_minimum": 25}
    for field in GOALS:
        value = raw.get(field)
        if value is None:
            continue
        minimum = 1 if field == "calorie_cap" else 0
        if type(value) not in (int, float) or not minimum <= value <= 10000:
            raise ValueError("Use a positive calorie cap and nonnegative macro targets.")
        goals[field] = value
    return goals


def station_name_key(name):
    name = re.sub(r"[’']s\b", "", name.casefold())
    return " ".join(re.findall(r"[^\W_]+", name))


def menu_context(day, meal, menus, *, include_items=False, station=None):
    if station is not None and (not isinstance(station, str) or not station_name_key(station)):
        raise ValueError("Use a dining station name.")
    station_key = station_name_key(station) if station else None

    groups = []
    for menu in menus:
        group = {"hall": menu.hall.name, "meal": menu.meal_period, "date": menu.service_date,
                 "starts": clock_label(menu.starts_at) if menu.starts_at is not None else None,
                 "ends": clock_label(menu.ends_at) if menu.ends_at is not None else None}
        if include_items:
            stations = {}
            for item in menu_items(menu):
                stations.setdefault(item.station or "Menu", []).append(item)
            group["station_names"] = list(stations)
            if station_key:
                exact = [name for name in stations if station_name_key(name) == station_key]
                selected = exact or [name for name in stations if station_key in station_name_key(name)]
            else:
                selected = list(stations)
            group["stations"] = []
            for name in selected:
                dishes = []
                for item in stations[name]:
                    info = {"name": item.dishes.name}
                    if _is_menu_category(item.dishes.name):
                        info["heading"] = True
                    else:
                        nutrition = dish_payload(item)
                        if nutrition["macros"]:
                            info.update({field: nutrition[field] for field in
                                         ("macros", "macro_ranges", "source", "serving_description")})
                    dishes.append(info)
                group["stations"].append({"name": name, "items": dishes})
        groups.append(group)
    return {"date": day, "meal": meal, "requested_station": station, "total_menus": len(groups),
            "menu_detail": "stations" if include_items else "hours_only", "menus": groups}


def resolve_hall(name):
    if name is None:
        return None
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Use a dining hall name.")
    name = name.strip().casefold()
    if campus_area_key(name):
        raise ValueError("Choose a specific dining hall for this request.")
    halls = live_halls()
    exact = [hall for hall in halls if name in (hall.eatery_id, hall.name.casefold())]
    matches = exact or [hall for hall in halls if name in hall.name.casefold()]
    if len(matches) == 1:
        return matches[0].eatery_id
    raise ValueError("Choose a known dining hall. Options: " + ", ".join(hall.name for hall in halls))


# Cornell Dining's published campus groups, keyed by stable Eatery IDs.
CAMPUS_HALL_IDS = {
    "north": {"43", "3", "4"},
    "central": {"20"},
    "west": {"31", "25", "26", "27", "29", "30"},
}


def campus_area_key(value):
    if not isinstance(value, str):
        return None
    value = " ".join(value.casefold().split()).removesuffix(" campus")
    return value if value in CAMPUS_HALL_IDS else None


def requested_campus_area(message):
    match = re.search(
        r"\b(north|central|west)\s+campus\b|\b(?:on|in|up)\s+(?:the\s+)?(north|central|west)\b(?!\s+star\b)",
        message, re.IGNORECASE,
    )
    return (match.group(1) or match.group(2)).casefold() if match else None


def tool_scope(arguments, today, message):
    day = menu_day(arguments.get("date"))
    meal = arguments.get("meal") or ("now" if day == today else "full_day")
    if meal not in meal_choices or (meal == "now" and day != today):
        raise ValueError("Open now uses today in Ithaca. Choose a meal for another date.")

    explicit_area = requested_campus_area(message)
    argument_area = arguments.get("campus_area")
    if argument_area is not None and campus_area_key(argument_area) is None:
        raise ValueError("Choose North, Central, or West Campus.")
    hall_name = arguments.get("hall")
    hall_area = campus_area_key(hall_name)
    campus_area = explicit_area or campus_area_key(argument_area) or hall_area
    if hall_area:
        hall_name = None
    if explicit_area and isinstance(hall_name, str):
        short_name = re.split(r"\s+dining\b", hall_name, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        if not re.search(r"\b" + re.escape(short_name) + r"\b", message, re.IGNORECASE):
            hall_name = None

    hall_id = resolve_hall(hall_name)
    menus = _available_menus(day, meal, hall_id)
    if campus_area is None:
        return day, meal, menus, None, []
    area_ids = CAMPUS_HALL_IDS[campus_area]
    candidates = [hall for hall in live_halls()
                  if hall.eatery_id in area_ids and (hall_id is None or hall.eatery_id == hall_id)]
    if hall_id is not None and not candidates:
        raise ValueError("The named dining hall is outside the requested campus area.")
    return day, meal, [menu for menu in menus if menu.hall.eatery_id in area_ids], campus_area, candidates


def saved_sources(arguments):
    name = arguments.get("dish")
    if not isinstance(name, str) or not name.strip():
        return {"error": "Name the dish whose source you want."}
    hall_id = resolve_hall(arguments.get("hall"))
    sources = {}
    names = _matching_words(name)
    for hall in live_halls():
        if hall_id is not None and hall.eatery_id != hall_id:
            continue
        for menu in hall.menus:
            if not menu.published:
                continue
            for item in menu_items(menu):
                if names != _matching_words(item.dishes.name):
                    continue
                data = dish_payload(item)
                url = data["source_url"]
                if not url or data["source"] not in ("usda", "ai"):
                    continue
                parsed = urlsplit(url)
                if parsed.scheme == "https" and parsed.hostname:
                    sources[url] = {"name": data["name"], "url": url,
                                    "source": "USDA FoodData Central" if data["source"] == "usda" else "Approved web reference",
                                    "serving": data["serving_description"]}
    return {"sources": list(sources.values())[:6]} if sources else {"error": "No approved source for that dish was found."}


def wants_source(message):
    return bool(re.search(
        r"\b(?:sources?|links?|citations?|cite|references?|usda record)\b|where.{0,70}(?:came|come|from|data|numbers)",
        message, re.IGNORECASE,
    ))


def draft_plan(menus, goals, day, meal):
    plate = choose_plan(menus, goals, full_day=meal == "full_day")
    if not plate:
        return None
    draft = snapshot(plate, day)
    for item in draft["items"]:
        item["dish"].pop("source_url", None)
    return {**draft, "goals": goals}


def run_assistant(message, goals, history, provider_connection, *, feed_status=None):
    provider, key = provider_connection
    now = ithaca_now()
    today = now.date().isoformat()
    open_menus = _available_menus(today, "now", None)
    context = {"local_time": now.isoformat(timespec="minutes"), "time_zone": "America/New_York",
               "goals": goals, "open_now": menu_context(today, "now", open_menus),
               "requested_campus_area": requested_campus_area(message)}
    if feed_status:
        context.update(eatery_last_synced=feed_status["imported_at"], eatery_note=feed_status["note"])

    def execute(tool, arguments):
        try:
            if tool == "nutrition_source":
                return saved_sources(arguments)
            day, meal, menus, area, halls = tool_scope(arguments, today, message)
            if tool == "get_menu":
                detail = menu_context(day, meal, menus, include_items=True, station=arguments.get("station"))
                if area:
                    detail.update(campus_area=area, halls_checked=[hall.name for hall in halls])
                return detail
            requested = cleaned_goals({**goals, **{
                name: arguments[name] for name in GOALS if arguments.get(name) is not None
            }})
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}

        if area:
            options = []
            for hall in halls:
                hall_menus = [menu for menu in menus if menu.hall_id == hall.id]
                draft = draft_plan(hall_menus, requested, day, meal) if hall_menus else None
                status = "match" if draft else "no_match" if hall_menus else "no_service"
                options.append({"hall": hall.name, "status": status, "plan": draft})
            return {"campus_area": area, "date": day, "meal": meal, "goals": requested, "hall_options": options}

        return draft_plan(menus, requested, day, meal) or {
            "error": "No combination with stored nutrition meets those targets in this menu selection."
        }

    return provider.chat(key, message, history, context, execute, wants_source(message))

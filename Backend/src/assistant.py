"""Server-side dining assistant using Eatery menus and the existing meal planner."""

import os
import re
from urllib.parse import urlsplit

from api_v1 import _available_menus
from dining import clock_label, dish_payload, ithaca_now, live_halls, menu_day, menu_items
from llm_common import GOALS, ProviderError
from nutrition import _is_menu_category, _matching_words
from nutrition_review import confirmed_sources
from planner import PLANNING_PERIODS, choose_plan, snapshot, target_distance
import gemini_client
import openai_client


meal_choices = PLANNING_PERIODS + ("now", "upcoming", "full_day")
MEAL_FOLLOWUP = re.compile(
    r"\s*(?:(?:and\s+)?(?:for\s+|at\s+)?)?(?:breakfast|lunch|dinner|tonight|later today)[?.!\s]*",
    re.IGNORECASE,
)


def llm_provider():
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    provider = os.environ.get("CAMPUSMACROS_LLM_PROVIDER")
    if provider is None:
        if gemini_key or gemini_client.vertex_configured():
            provider = "gemini"
        else:
            provider = "openai"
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
    goals = {}
    for field in GOALS:
        value = raw.get(field)
        if value is None:
            continue
        minimum = 1 if field in ("calorie_cap", "calorie_target") else 0
        if type(value) not in (int, float) or not minimum <= value <= 10000:
            raise ValueError("Use a positive calorie cap and nonnegative macro targets.")
        goals[field] = value
    if "calorie_target" not in goals:
        goals.setdefault("calorie_cap", 700)
    if "protein_maximum" in goals:
        goals.setdefault("protein_minimum", 0)
        if goals["protein_maximum"] < goals["protein_minimum"]:
            raise ValueError("Use an ordered protein range, such as 30–40 g.")
    else:
        goals.setdefault("protein_minimum", 25)
    return goals


def stated_goals(message):
    result = {}
    patterns = {
        "calorie_target": r"(?:[~≈]\s*|\b(?:around|about|roughly|approximately|near)\s+)(\d+)\s*(?:kcal|calories?)\b",
        "calorie_cap": r"\b(?:under|below|at most|up to|no more than)\s+(\d+)\s*(?:kcal|calories?)\b",
        "protein_minimum": r"\b(?:at least|minimum of)\s+(\d+)\s*(?:g|grams?)\s*(?:of\s+)?protein\b",
    }
    for name, pattern in patterns.items():
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            result[name] = int(match.group(1))
    interval = re.search(
        r"\b(\d+)\s*(?:g\s*)?(?:[-–—]|\bto\b)\s*(\d+)\s*(?:g|grams?)\s*(?:of\s+)?protein\b",
        message, re.IGNORECASE,
    )
    if interval:
        result["protein_minimum"], result["protein_maximum"] = map(int, interval.groups())
    return result


def meal_request_context(message, history):
    if MEAL_FOLLOWUP.fullmatch(message):
        for turn in reversed(history):
            previous = turn["content"]
            if turn["role"] == "user" and not MEAL_FOLLOWUP.fullmatch(previous) and asks_for_food(previous):
                return previous + " " + message
    return message


def explicitly_now(message):
    return bool(re.search(r"\b(?:right now|currently|at the moment|open now|now)\b", message, re.IGNORECASE))


def station_name_key(name):
    name = re.sub(r"[’']s\b", "", name.casefold())
    return " ".join(re.findall(r"[^\W_]+", name))


def menu_stations(menu, station_key):
    stations = {}
    for item in menu_items(menu):
        station_name = item.station or "Menu"
        if station_name not in stations:
            stations[station_name] = []
        stations[station_name].append(item)

    station_names = list(stations)
    selected_stations = station_names
    if station_key:
        exact = [name for name in station_names if station_name_key(name) == station_key]
        if exact:
            selected_stations = exact
        else:
            selected_stations = [name for name in station_names if station_key in station_name_key(name)]

    results = []
    for name in selected_stations:
        dishes = []
        for item in stations[name]:
            dish = {"name": item.dishes.name}
            if _is_menu_category(item.dishes.name):
                dish["heading"] = True
            else:
                nutrition = dish_payload(item)
                if nutrition["macros"]:
                    dish["macros"] = nutrition["macros"]
                    dish["macro_ranges"] = nutrition["macro_ranges"]
                    dish["source"] = nutrition["source"]
                    dish["serving_description"] = nutrition["serving_description"]
            dishes.append(dish)
        results.append({"name": name, "items": dishes})
    return station_names, results


def menu_context(day, meal, menus, *, include_items=False, station=None):
    station_key = None
    if station is not None:
        if not isinstance(station, str):
            raise ValueError("Use a dining station name.")
        station_key = station_name_key(station)
        if not station_key:
            raise ValueError("Use a dining station name.")

    groups = []
    for menu in menus:
        group = {
            "hall": menu.hall.name,
            "meal": menu.meal_period,
            "date": menu.service_date,
            "starts": None,
            "ends": None,
        }
        if menu.starts_at is not None:
            group["starts"] = clock_label(menu.starts_at)
        if menu.ends_at is not None:
            group["ends"] = clock_label(menu.ends_at)
        if include_items:
            group["station_names"], group["stations"] = menu_stations(menu, station_key)
        groups.append(group)

    return {
        "date": day,
        "meal": meal,
        "requested_station": station,
        "total_menus": len(groups),
        "menu_detail": "stations" if include_items else "hours_only",
        "menus": groups,
    }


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


def halls_in_message(message, halls):
    matches = []
    for hall in halls:
        name = re.split(r"\s+(?:House|Dining)\b", hall.name, maxsplit=1)[0]
        if re.search(r"\b" + re.escape(name) + r"\b", message, re.IGNORECASE):
            matches.append(hall)
    return matches


def asks_for_food(message):
    return bool(re.search(
        r"\b(?:menus?|items?|dishes?|foods?|stations?|grill|serving|serve|served|eat|meals?|"
        r"breakfast|lunch|dinner|options?|calories|protein|carbs|macros|recommend)\b"
        r"|\bwhat(?:['’]s| is)\s+at\b|\b(?:have|has|offering|available)\b",
        message, re.IGNORECASE,
    ))


def asks_for_current_service(message):
    if explicitly_now(message):
        return True
    return not re.search(
        r"\b(?:breakfast|brunch|lunch|dinner|late night|today|tonight|tomorrow|yesterday|"
        r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|morning|afternoon|evening|"
        r"next|last|later|before|after|full day|all day|all meals)\b"
        r"|\b\d{1,2}(?::\d{2}|\s*[ap]\.?m\.?)\b|\b\d{4}-\d{2}-\d{2}\b|\d{1,2}/\d{1,2}",
        message, re.IGNORECASE,
    )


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
    if match is None:
        return None
    return (match.group(1) or match.group(2)).casefold()


def tool_scope(arguments, today, message, named_hall=None, open_menus=None):
    day = menu_day(arguments["date"]) if arguments.get("date") else today
    meal = arguments.get("meal")
    if not meal:
        if day == today:
            meal = "now"
        else:
            meal = "full_day"
    if meal not in meal_choices or (meal == "now" and day != today):
        raise ValueError("Open now uses today in Ithaca. Choose a meal for another date.")

    explicit_area = requested_campus_area(message)
    argument_area = arguments.get("campus_area")
    area_key = campus_area_key(argument_area)
    if argument_area is not None and area_key is None:
        raise ValueError("Choose North, Central, or West Campus.")
    hall_name = named_hall or arguments.get("hall")
    hall_area = campus_area_key(hall_name)
    campus_area = explicit_area or area_key or hall_area
    if hall_area:
        hall_name = None
    if explicit_area and named_hall is None and isinstance(hall_name, str):
        short_name = re.split(r"\s+dining\b", hall_name, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        if not re.search(r"\b" + re.escape(short_name) + r"\b", message, re.IGNORECASE):
            hall_name = None

    hall_id = resolve_hall(hall_name)
    if meal == "now" and open_menus is not None:
        menus = [menu for menu in open_menus if hall_id is None or menu.hall.eatery_id == hall_id]
    elif meal == "upcoming":
        menus = _available_menus(day, "full_day", hall_id)
    else:
        menus = _available_menus(day, meal, hall_id)
    if campus_area is None:
        return day, meal, menus, None, []
    area_ids = CAMPUS_HALL_IDS[campus_area]
    candidates = []
    for hall in live_halls():
        if hall.eatery_id not in area_ids:
            continue
        if hall_id is None or hall.eatery_id == hall_id:
            candidates.append(hall)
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
                if data["source"] == "reference":
                    for reference in confirmed_sources(item.dishes.id):
                        url = reference["url"]
                        sources[url, reference["reference"]] = {
                            "name": data["name"], "url": url, "source": reference["publisher"],
                            "serving": data["serving_description"], "reference": reference["reference"],
                        }
                    continue
                url = data["source_url"]
                if not url or data["source"] not in ("usda", "ai"):
                    continue
                parsed = urlsplit(url)
                if parsed.scheme == "https" and parsed.hostname:
                    sources[url] = {"name": data["name"], "url": url,
                                    "source": "USDA FoodData Central" if data["source"] == "usda" else "Approved web reference",
                                    "serving": data["serving_description"]}
    if not sources:
        return {"error": "No approved source for that dish was found."}
    return {"sources": list(sources.values())[:6]}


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
    draft["goals"] = goals
    totals = draft["macros"]
    draft["target_fit"] = "closest" if target_distance(totals["calories"], totals["protein"], goals) > 0.00001 else "match"
    if meal != "full_day":
        menu = plate[0][0].menu
        draft["meal"] = menu.meal_period
        draft["starts"] = clock_label(menu.starts_at) if menu.starts_at is not None else None
    return draft


def menu_suggestions(menus):
    if not menus:
        return []
    items = []
    for menu in menus:
        for item in menu_items(menu):
            name = item.dishes.name
            if not _is_menu_category(name) and name not in items:
                items.append(name)
            if len(items) >= 3:
                return items
    return items


def unverified_plan_reply(menus):
    options = menu_suggestions(menus)
    if options:
        return "The menu lists " + ", ".join(options) + ". I can’t verify a plate against your targets from these estimates yet."
    return "I couldn’t confirm a published menu for that time."


def campus_plans(area, halls, menus, goals, day, meal):
    options = []
    for hall in halls:
        hall_menus = [menu for menu in menus if menu.hall_id == hall.id]
        plan = None
        status = "no_service"
        if hall_menus:
            plan = draft_plan(hall_menus, goals, day, meal)
            if plan:
                status = plan["target_fit"]
            else:
                status = "no_match"
        option = {"hall": hall.name, "status": status, "plan": plan}
        if status == "no_match":
            option["menu_ideas"] = menu_suggestions(hall_menus)
        options.append(option)

    return {
        "campus_area": area,
        "date": day,
        "meal": meal,
        "goals": goals,
        "hall_options": options,
    }


def menu_reply(result):
    if "error" in result:
        return result["error"]

    area = result.get("campus_area")
    scope = result.get("hall") or (f"{area.title()} Campus" if area else "Cornell dining halls")
    if not result["menus"]:
        if result["meal"] == "now":
            return f"The Eatery schedule shows no service open right now at {scope}."
        return f"Eatery has no {result['meal'].replace('_', ' ')} service listed for {scope} on {result['date']}."

    sections = []
    for menu in result["menus"]:
        lines = [f"{menu['hall']} · {menu['meal'].title()} · {menu['date']}"]
        if menu["starts"] and menu["ends"]:
            lines[0] += f" · {menu['starts']}–{menu['ends']}"
        for station in menu["stations"]:
            items = [item["name"] for item in station["items"]]
            lines.append(f"{station['name']}: " + ", ".join(items))
        if not menu["stations"]:
            station = result["requested_station"]
            if station and menu["station_names"]:
                lines.append(f'Eatery does not list a station named "{station}" for this service.')
            else:
                lines.append("Eatery does not list any dishes for this service.")
        sections.append("\n".join(lines))
    return "\n\n".join(sections)


def plan_reply(result):
    if "error" in result:
        return result["error"]
    if "hall_options" in result:
        lines = []
        unverified = []
        for option in result["hall_options"]:
            hall = option["hall"]
            if option["status"] == "no_service":
                continue
            elif option["status"] == "no_match":
                if option["menu_ideas"]:
                    unverified.append(f"{hall} lists " + ", ".join(option["menu_ideas"]) + ".")
            else:
                lines.append(f"{hall}: {plan_reply(option['plan'])}")
        if unverified:
            lines.append("Other menu ideas whose totals I can’t verify:\n" + "\n".join(unverified))
        return "\n\n".join(lines) or "I couldn’t confirm a published service on that campus at the requested time."

    lines = []
    if result.get("target_fit") == "closest":
        lines.append("Closest estimate I found. It falls outside at least one of your approximate targets.")
    if result.get("meal"):
        service = f"{result['meal'].title()} on {result['date']}"
        if result.get("starts"):
            service += f" · service starts {result['starts']}"
        lines.append(service)
    for item in result["items"]:
        dish = item["dish"]
        lines.append(f"- {dish['name']} ({dish['hall_name']}, {item['portion']:g} reference servings)")
    totals = result["macros"]
    lines.append(f"Estimated total: ~{totals['calories']:g} kcal, ~{totals['protein']:g} g protein, "
                 f"~{totals['carbs']:g} g carbs, ~{totals['fat']:g} g fat.")
    return "\n".join(lines)


def run_assistant(message, goals, history, provider_connection, *, feed_status=None):
    provider, key = provider_connection
    now = ithaca_now()
    today = now.date().isoformat()
    open_menus = _available_menus(today, "now", None)
    halls = live_halls()
    intent = meal_request_context(message, history)
    named_halls = halls_in_message(intent, halls)
    area_requested = requested_campus_area(intent)
    goals_in_text = stated_goals(intent)
    requested_now = explicitly_now(message)
    later = bool(re.search(r"\b(?:later(?: today| in the day)?|upcoming)\b", message, re.IGNORECASE))
    period = re.search(r"\b(breakfast|lunch|dinner|tonight)\b", message, re.IGNORECASE)
    food_question = asks_for_food(message)
    named_hall = named_halls[0].name if len(named_halls) == 1 else None
    current_service = bool((named_hall or area_requested) and food_question and asks_for_current_service(message))
    if not named_halls and not area_requested and food_question and re.search(
        r"\b(?:there|(?:that|same) (?:dining )?hall|its menu)\b", message, re.IGNORECASE
    ):
        # Resolve "there" from the user's messages without trusting earlier model guesses.
        for turn in reversed(history):
            if turn["role"] == "user":
                named_halls = halls_in_message(turn["content"], halls)
                if named_halls:
                    break
        if len(named_halls) == 1:
            named_hall = named_halls[0].name
    context = {
        "local_time": now.isoformat(timespec="minutes"),
        "time_zone": "America/New_York",
        "goals": goals,
        "open_now": menu_context(today, "now", open_menus),
        "requested_campus_area": area_requested,
    }
    if feed_status:
        context.update(eatery_last_synced=feed_status["imported_at"], eatery_note=feed_status["note"])

    looked_up = {}

    def execute(tool, arguments):
        if tool == "nutrition_source":
            try:
                return saved_sources(arguments)
            except ValueError as exc:
                return {"error": str(exc)}
        result = dining_result(tool, arguments)
        looked_up.setdefault(tool, []).append(result)
        return result

    def dining_result(tool, arguments):
        try:
            scope = arguments.copy()
            if named_hall:
                scope["campus_area"] = area_requested
            if current_service or requested_now:
                scope["date"] = today
                scope["meal"] = "now" if tool == "get_menu" or requested_now else "upcoming"
            if tool == "build_meal_plan" and not requested_now:
                if period:
                    period_name = period.group(1).casefold()
                    scope["meal"] = "dinner" if period_name == "tonight" else period_name
                elif later or (scope.get("date") in (None, today) and scope.get("meal") in (None, "now")):
                    scope["meal"] = "upcoming"
            day, meal, menus, area, halls = tool_scope(scope, today, intent, named_hall, open_menus)
            if meal == "upcoming":
                boundary = now.timestamp()
                if later:
                    menus = [menu for menu in menus if menu.starts_at is not None and menu.starts_at > boundary]
                else:
                    menus = [menu for menu in menus if menu.ends_at is not None and menu.ends_at > boundary]
                menus.sort(key=lambda menu: (menu.starts_at is None, menu.starts_at))
            if tool == "get_menu":
                if meal == "now" and not menus and not requested_now:
                    scope["meal"] = "upcoming"
                    _, _, upcoming, _, _ = tool_scope(scope, today, intent, named_hall, open_menus)
                    upcoming = [menu for menu in upcoming if menu.starts_at and menu.starts_at > now.timestamp()]
                    if upcoming:
                        first_start = min(menu.starts_at for menu in upcoming)
                        menus = [menu for menu in upcoming if menu.starts_at == first_start]
                        meal = "upcoming"
                detail = menu_context(day, meal, menus, include_items=True, station=arguments.get("station"))
                if named_hall or scope.get("hall"):
                    detail["hall"] = named_hall or scope["hall"]
                if area:
                    detail.update(campus_area=area, halls_checked=[hall.name for hall in halls])
                return detail
            requested_goals = goals.copy()
            for name in GOALS:
                value = arguments.get(name)
                if value is not None:
                    requested_goals[name] = value
            requested_goals.update(goals_in_text)
            if "calorie_target" in requested_goals and "calorie_cap" not in goals_in_text:
                if "calorie_target" in goals_in_text or arguments.get("calorie_cap") is None:
                    requested_goals.pop("calorie_cap", None)
            requested = cleaned_goals(requested_goals)
        except (ValueError, TypeError) as exc:
            return {"error": str(exc)}

        if area:
            return campus_plans(area, halls, menus, requested, day, meal)

        plan = draft_plan(menus, requested, day, meal)
        if plan is None:
            return {"error": unverified_plan_reply(menus)}
        return plan

    source_requested = wants_source(message)
    reply, draft, sources = provider.chat(key, message, history, context, execute, source_requested)
    plan_results = looked_up.get("build_meal_plan", [])
    menu_results = looked_up.get("get_menu", [])
    if draft is not None:
        reply = plan_reply(draft)
    elif plan_results:
        reply = plan_reply(plan_results[-1])
    elif goals_in_text and (named_hall or area_requested) and not source_requested:
        result = dining_result("build_meal_plan", {})
        if "error" not in result:
            draft = result
        reply = plan_reply(result)
    elif menu_results:
        sections = []
        for result in menu_results:
            section = menu_reply(result)
            if section not in sections:
                sections.append(section)
        reply = "\n\n".join(sections)
    elif current_service and not source_requested:
        reply = menu_reply(dining_result("get_menu", {}))
    elif (named_halls or area_requested) and food_question and not source_requested:
        reply = "I couldn't verify the menu for that request. Try asking for the hall and meal again."
    if feed_status and feed_status.get("note") and (menu_results or plan_results or current_service):
        reply = feed_status["note"] + "\n\n" + reply
    return reply, draft, sources

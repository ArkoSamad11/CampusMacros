# CampusMacros backend

A Flask API for Cornell dining halls. It downloads menus from AppDev's Eatery API, finds
calories and macros for every food, saves meal plans for each user, and runs a chatbot
powered by Gemini that can answer questions like *"~800 calorie dinner on North Campus"*
or *"how many calories are in fried vegan tenders?"*.

## How it fits together

| File | What it does |
| --- | --- |
| `app.py` | Flask app and every route |
| `db.py` | SQLAlchemy models |
| `auth.py` | Password hashing and session tokens |
| `eatery.py` | Downloads dining hall menus from Eatery |
| `nutrition.py` | Finds a food's nutrition: our database → USDA → Gemini web search |
| `gemini.py` | The only file that talks to the Gemini API |
| `chatbot.py` | The chatbot's instructions and the three tools Gemini can call |
| `planner.py` | Picks dishes that add up close to a calorie goal |
| `sync_data.py` | Background jobs that refresh menus and fill in nutrition |
| `utils.py` | Ithaca date and time helpers |

### Finding a food's nutrition

1. **Our database.** Every lookup is saved in the `foods` table, including misses, so each
   food is searched only once. Names are matched without case, punctuation or word order,
   so "Fried Vegan Tenders" and "vegan tenders, fried" are the same food.
2. **USDA FoodData Central**, including packaged (Branded) foods. Values are per 100 g.
3. **Gemini with Google Search**, only when USDA has no match. The result is saved only if
   Gemini actually searched the web and the macros roughly add up to the calories
   (4 kcal per gram of protein and carbs, 9 per gram of fat). These foods have
   `"source": "ai"` so the app can label them as estimates.

### The chatbot

`POST /api/chat/` sends the user's message to Gemini along with three Python functions it
may call: `look_up_calories`, `get_menu`, and `build_meal`. Gemini decides which ones to
call and writes the reply. The numbers always come from our database and `planner.py`,
not from the model's memory. When `build_meal` suggests meals, they are returned in
`meal_plans` so the app can offer a "Save" button.

### Database

```
users ─┬─< user_sessions
       └─< meal_plans ─< meal_plan_items >─ foods ─< menu_items >─ menus >─ dining_halls
```

`meal_plan_items` connects meal plans and foods (many-to-many) and stores the servings.

## Running locally

Requires Python 3.11 or newer.

```sh
cd Backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your GEMINI_API_KEY and USDA_API_KEY
set -a; source .env; set +a

cd src
python sync_data.py menus            # download menus
python sync_data.py nutrition 40     # look up nutrition for 40 menu foods
python app.py                        # http://127.0.0.1:8000
```

Get a free USDA key at <https://fdc.nal.usda.gov/api-key-signup>. Without one the shared
`DEMO_KEY` is used, which is rate-limited, and failed USDA lookups fall back to the
slower Gemini search.

## Running with Docker

```sh
cd Backend
cp .env.example .env   # add your keys
docker compose up -d --build
```

This starts two containers that share one database volume. `api` serves the API on port 8000
with gunicorn. `worker` refreshes menus and fills in missing nutrition every 15 minutes, so
slow network calls never happen inside a user's request. To use PostgreSQL instead of SQLite,
set `DATABASE_URL` and add a PostgreSQL driver to `requirements.txt`.

## API specification

All requests and responses are JSON. Errors look like `{"error": "Message"}`.

Routes marked 🔒 need the header `Authorization: Bearer <session_token>`. Without a valid
token they return `401`.

### Users

#### `POST /api/register/`
Request:
```json
{"username": "sam", "password": "a-long-password"}
```
Response `201`:
```json
{
  "user": {"id": 1, "username": "sam"},
  "session_token": "kJ3...",
  "session_expiration": 1764885600,
  "refresh_token": "p9Q..."
}
```
Errors: `400` missing or invalid fields (password must be 8 to 128 characters), `409` username taken.

#### `POST /api/login/`
Request and response are the same as register, with status `200`. Errors: `401` wrong username or password.

#### `POST /api/session/`
Gets new tokens when the session expires (sessions last 24 hours). Send the **refresh token** as
`Authorization: Bearer <refresh_token>`.
Response `200`: `{"session_token": "...", "session_expiration": 1764972000, "refresh_token": "..."}`.
The old tokens stop working. Errors: `401`.

#### `POST /api/logout/`
Send `Authorization: Bearer <session_token>`. Response `200`: `{"message": "Logged out."}`. Errors: `401`.

### Dining halls

#### `GET /api/halls/?date=2026-12-03`
`date` is optional and defaults to today in Ithaca. Response `200`:
```json
[
  {
    "id": 43,
    "name": "Morrison Dining",
    "campus_area": "north",
    "location": "Toni Morrison Hall",
    "open_now": true,
    "hours_summary": "7:00 AM–10:30 AM, 11:00 AM–2:00 PM, 5:00 PM–8:30 PM"
  }
]
```
Errors: `400` invalid date.

#### `GET /api/halls/<hall_id>/menu/?meal=dinner&date=2026-12-03`
`meal` is `breakfast`, `lunch` (default) or `dinner`. Response `200`:
```json
{
  "hall_id": 43,
  "date": "2026-12-03",
  "meal": "dinner",
  "dishes": [
    {
      "id": 57,
      "name": "Grilled Chicken Breast",
      "station": "Grill",
      "serving_description": "100 g",
      "macros": {"calories": 165.0, "protein": 31.0, "carbs": 0.0, "fat": 3.6},
      "source": "usda",
      "source_name": "USDA FoodData Central: Chicken breast, grilled without sauce, skin not eaten"
    }
  ]
}
```
`macros`, `serving_description` and `source` are `null` until the food's nutrition is found.
Errors: `400` invalid meal or date, `404` dining hall not found.

### Foods

#### `GET /api/foods/<food_id>/`
Response `200`: one food, in the same shape as a dish without `station`. Errors: `404`.

#### 🔒 `POST /api/foods/lookup/`
Finds a food's nutrition. The first lookup of a new food may take a few seconds while USDA and
the web are searched.

Request:
```json
{"name": "fried vegan tenders"}
```
Response `200`:
```json
{
  "id": 34,
  "name": "fried vegan tenders",
  "serving_description": "3 pieces (85 g)",
  "macros": {"calories": 190.0, "protein": 13.0, "carbs": 15.0, "fat": 9.0},
  "source": "ai",
  "source_name": "Web search: gardein.com"
}
```
Errors: `400` empty name, `404` no reliable data found, `502` Gemini unavailable.

### Meal plans

#### 🔒 `GET /api/meal-plans/`
Your meal plans, newest first. Response `200`: a list of meal plans (see below).

#### 🔒 `GET /api/meal-plans/<plan_id>/`
Response `200`:
```json
{
  "id": 8,
  "name": "North dinner",
  "date": "2026-12-03",
  "items": [
    {
      "food_id": 57,
      "name": "Grilled Chicken Breast",
      "servings": 1.5,
      "serving_description": "100 g",
      "macros": {"calories": 247.5, "protein": 46.5, "carbs": 0.0, "fat": 5.4}
    }
  ],
  "totals": {"calories": 248, "protein": 47, "carbs": 0, "fat": 5}
}
```
Errors: `404` if the plan doesn't exist or belongs to another user.

#### 🔒 `POST /api/meal-plans/`
Request (`date` is optional; `servings` is 0.5, 1, 1.5 or 2 and defaults to 1):
```json
{
  "name": "North dinner",
  "date": "2026-12-03",
  "items": [{"food_id": 57, "servings": 1.5}]
}
```
Response `201`: the saved meal plan. Errors: `400` invalid fields, `404` unknown `food_id`,
`409` you already have a plan with that name.

#### 🔒 `DELETE /api/meal-plans/<plan_id>/`
Response `200`: the deleted meal plan. Errors: `404`.

### Chatbot

#### 🔒 `POST /api/chat/`
`history` is optional and holds up to 10 earlier messages, oldest first.
```json
{
  "message": "~800 calorie dinner on north campus",
  "history": [
    {"role": "user", "content": "Hi!"},
    {"role": "assistant", "content": "Hi! How can I help with dining today?"}
  ]
}
```
Response `200`:
```json
{
  "reply": "Here's an ~800 calorie dinner at each North Campus dining hall: ...",
  "meal_plans": [
    {
      "hall": "Morrison Dining",
      "meal": "dinner",
      "date": "2026-12-03",
      "items": [{"food_id": 57, "name": "Grilled Chicken Breast", "servings": 2, "serving_description": "100 g", "macros": {"calories": 330.0, "protein": 62.0, "carbs": 0.0, "fat": 7.2}}],
      "totals": {"calories": 795, "protein": 70, "carbs": 80, "fat": 20}
    }
  ]
}
```
To save a suggested meal, send its `items` (`food_id` and `servings`) to `POST /api/meal-plans/`.
Errors: `400` invalid message or history, `429` more than 20 messages a minute,
`502` Gemini unavailable or not configured.

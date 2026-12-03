# CampusMacros backend

The API uses the Cornell Eatery feed for menus and hours. Flask stores menus, accounts, and meal plans in SQLite. Gemini receives requests from Flask using the server’s credential.

## Run locally

Install `Backend/requirements.txt`, then run these commands from `Backend/src`.

```sh
export CAMPUSMACROS_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export CAMPUSMACROS_LOCAL_HTTP=1
python sync_data.py menus
python app.py
```

Use a stable session secret across production restarts. Menu and nutrition imports run against the same SQLite database as the API. Set `CAMPUSMACROS_INSTANCE_PATH` to the absolute directory on a persistent volume for both processes. An existing database gets new account and ownership tables at startup. Legacy plans without an owner are retained in SQLite and omitted from account-scoped API responses.

## Deployment start command

Install `Backend/requirements.txt`. From `Backend/src`, run the API behind the host's HTTPS proxy.

```sh
gunicorn --no-control-socket --bind "${CAMPUSMACROS_BIND:-127.0.0.1:${PORT:-8000}}" --timeout 120 app:app
```

Set `CAMPUSMACROS_BIND` to the address required by your host if its proxy runs outside the API's network namespace. Give the service and the scheduled worker a shared, persistent instance directory. Set `GEMINI_API_KEY` in the service's secret settings and use a Gemini Developer API project on the Free Tier for zero-cost testing. On-device testing through Xcode and TestFlight or App Store distribution are separate from the Flask hosting setup.

## Authentication and Gemini

- Store `CAMPUSMACROS_SESSION_SECRET` and `GEMINI_API_KEY` in the host’s secret settings. Set `CAMPUSMACROS_LLM_PROVIDER=gemini` to select Gemini explicitly. `CAMPUSMACROS_GEMINI_MODEL` can override the model. The provider also supports Vertex AI with `GOOGLE_CLOUD_PROJECT` and Application Default Credentials.
- Serve the production API over HTTPS. Leave `CAMPUSMACROS_LOCAL_HTTP` unset. Set `CAMPUSMACROS_ORIGIN` to the public browser origin if a reverse proxy terminates HTTPS and browser requests include an Origin header.
- Set `CAMPUSMACROS_SIGNUP_CODE` for an invite-only demo. Keep login and registration rate-limited at the host or gateway. Signed-in chat has a per-account limit of 20 requests per minute.
- Apps send the CampusMacros session cookie issued by sign-in. The Gemini key stays on the server. A trusted server may still use `Authorization: Bearer <CAMPUSMACROS_CHAT_ACCESS_TOKEN>` to call chat. A chat draft from that server-to-server mode has no user-bound save token.

## API contract

The examples show essential response fields. Validation errors return `{"error":"…"}`. Menu and status routes are public. Saved plans and signed-in chat require a session.

| Method and path | Request example | Response example |
| --- | --- | --- |
| `POST /v1/auth/register` | `{"name":"Sam","password":"a-private-passphrase","signup_code":"optional-invite"}` | `201` with `{"account":{"id":1,"name":"Sam"}}` and a session cookie |
| `POST /v1/auth/login` | `{"name":"Sam","password":"a-private-passphrase"}` | `200` with `{"account":{"id":1,"name":"Sam"}}` and a session cookie |
| `GET /v1/auth/session` | Read current session | `200` with `{"account":{"id":1,"name":"Sam"}}` or `{"account":null}` |
| `DELETE /v1/auth/session` | Sign out | `200` with `{"account":null}` |
| `GET /v1/status` | Read menu refresh state | `200` with `{"imported_at":"2026-12-03T12:00:00-05:00","note":null}` |
| `GET /v1/halls` | `?date=2026-12-03` | `200` with `[{"id":"3","name":"North Star Dining Room","open_now":true}]` |
| `GET /v1/halls/{hall_id}/menu` | `/v1/halls/3/menu?meal=dinner&date=2026-12-03` | `200` with `{"hall_id":"3","date":"2026-12-03","meal":"dinner","dishes":[{"id":"123","name":"Rice","macros":null,"source":null,"nutrition_status":"unavailable"}]}` |
| `GET /v1/meal-plans` | List your plans | `200` with `[{"id":8,"name":"Dinner","date":"2026-12-03","items":[],"goals":null,"prompt":null}]` |
| `GET /v1/meal-plans/{id}` | `/v1/meal-plans/8` | `200` with the saved plan or `404` if it cannot be found for this account |
| `POST /v1/meal-plans` | `{"name":"Dinner","date":"2026-12-03","items":[{"menu_item_id":"123","portion":1}]}` | `201` with the saved plan, including ID, items, date, and macro totals |
| `DELETE /v1/meal-plans/{id}` | `/v1/meal-plans/8` | `200` with `{"message":"Meal plan deleted successfully"}` or `404` |
| `POST /v1/chat` | `{"message":"Find me dinner under 800 calories with at least 20 g protein."}` | `200` with `{"reply":"…","draft":null,"sources":[]}` or a populated draft when the planner finds a plate |

Dates are Ithaca dates in `YYYY-MM-DD` format and default to today. Hall IDs and menu item IDs are strings in menu responses. Plate saves accept a menu item ID as a decimal string or integer. Menu nutrition states are `available`, `awaiting_lookup`, `pending_review`, `menu_category`, and `unavailable`. `macros` and `source` can be null. The API does not supply a numeric confidence score. Estimate ranges can be read from `macro_ranges`.

To generate and save a plan in one API call, send `{"calorie_cap":800,"protein_minimum":20,"meal":"dinner","hall_id":"3"}` to `POST /v1/meal-plans`. If stored nutrition cannot satisfy the goals, it returns `422`. Names are unique within an account and duplicates return `409`.

Chat accepts up to eight recent `history` messages with `role` and `content`, plus numeric `goals`. A draft contains the date, goals, dishes, portions, and estimated totals. For a campus area, each matching entry in `draft.hall_options` has its own `plan.save_token`. A single plate has `draft.save_token`.

Meal planning defaults to the remaining services for the requested day when a time is omitted. Explicit requests for right now only check services that are open. `calorie_cap` is a hard limit. `calorie_target` allows a 10% tolerance, and `protein_minimum` and `protein_maximum` together describe a target range. A draft with `target_fit: "closest"` falls outside an approximate target while respecting any hard limit.

To save exactly what chat showed, send `{"name":"Dinner","draft_token":"<save_token>","include_prompt":true}` to `POST /v1/meal-plans`. The token is tied to the account and lasts an hour. The backend saves the signed date, goals, portions, and totals. Omit `include_prompt` to keep the prompt out of the saved plan. Chat can return `400` for invalid input, `401` without authorization, `429` at the chat limit, `503` when the provider is unconfigured, or `502` on a provider error.

## Menu refresh and nutrition review

Run `python sync_data.py menus --watch 15` as one separate worker per SQLite database, or schedule `python sync_data.py menus` every 15 minutes on the backend host. Both the worker and web service must use the same persistent instance directory. The worker retains previously imported menus on refresh failure. Read `GET /v1/status` to show the last successful refresh and any freshness note.

Set `USDA_API_KEY` on the worker. Use `python review_nutrition.py prepare --limit 20 --watch 15` to cache USDA matches. Keep one worker per SQLite database.

Run `python review_nutrition.py confirm path/to/references.json` to import researched nutrition. The JSON list contains entries with a menu `dish` name and two comparable `sources`. Each source has a `publisher`, HTTPS `url`, `reference` name, serving weight in `grams`, and a `macros` object containing `calories`, `protein`, `carbs`, and `fat`. Verify that the sources use independent data and describe a comparable preparation before importing. The command compares all four values per 100 g and caches a range only when they agree within 20% of their average or a small absolute tolerance. Menu and chat requests use the saved nutrition. Gemini handles conversation and retrieval.

Inspect earlier web proposals with `python review_nutrition.py pending` and record a decision using `python review_nutrition.py review <dish-id> approved` or `rejected`.

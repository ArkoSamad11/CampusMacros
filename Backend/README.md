# CampusMacros assistant backend

Flask reads dining hours, stations, and dishes from SQLite. Install the packages in `Backend/requirements.txt`, then run these commands from `Backend/src`.

```sh
python sync_data.py menus
python sync_data.py nutrition
python app.py
```

The nutrition import reads `USDA_API_KEY` from the server environment. Refresh menus before testing another date. In a deployment, schedule the menu import to run on the backend host.

## Configure model access

Set credentials through the server's secret configuration.

- Gemini Developer API uses `GEMINI_API_KEY`.
- Vertex AI uses `GOOGLE_CLOUD_PROJECT` and Application Default Credentials. For a local service-account file, set `GOOGLE_APPLICATION_CREDENTIALS` to its path.
- OpenAI uses `OPENAI_API_KEY`.

Use `CAMPUSMACROS_GEMINI_MODEL` to select the Gemini model. To choose a provider explicitly, set `CAMPUSMACROS_LLM_PROVIDER` to `gemini` or `openai`.

Generate a random `CAMPUSMACROS_CHAT_ACCESS_TOKEN` for the trusted server that calls the chat route. Keep this token and the model credentials on the server. In a deployment, the authenticated application backend calls the route on behalf of each user.

## Chat API

`POST /v1/chat` requires the `Authorization: Bearer <server access token>` header. The simplest JSON body has one field.

```json
{"message": "Which North Campus dining halls are open right now?"}
```

The caller can also send numeric `goals` and manage up to eight recent `history` entries, each with a `role` and `content`.

- `reply` contains the assistant's answer.
- `draft` contains a meal plan when available. Portions and totals come from stored nutrition. A campus-area draft includes `hall_options` with a matching plan or availability status for each hall checked.
- `sources` contains nutrition references when the user asks for them.

For a question about what a hall is serving now, chat checks which Eatery service is open at the current time in Ithaca. Menu replies use the published dish names for that service. A question can also specify a different meal, date, or station.

The route returns `400` for invalid input, `401` for invalid authorization, `503` when the service is unconfigured, or `502` when the model call fails.

## Nutrition review

1. Run `python review_nutrition.py prepare` to check up to eight dishes. It tries USDA before requesting a web estimate.
2. Run `python review_nutrition.py pending` to see the proposed estimates and their sources.
3. Run `python review_nutrition.py review <dish-id> approved` or use `rejected` to record a decision. Menu nutrition and the planner use web estimates after approval.

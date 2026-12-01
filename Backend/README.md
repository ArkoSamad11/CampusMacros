# CampusMacros assistant backend

The Flask backend reads dining hours, stations, and dishes from the local SQLite database. Run the existing menu and USDA import commands after installing `Backend/requirements.txt`.

```sh
python sync_data.py menus
python sync_data.py nutrition
python app.py
```

Run these commands from `Backend/src`. The USDA import reads `USDA_API_KEY` from the server environment. Refresh menus before testing a new service date. Run a periodic menu sync on the backend host for a deployment.

## Configure model access

Set credentials through the server's secret configuration. Set `GEMINI_API_KEY` for Gemini Developer API access. Vertex AI uses `GOOGLE_CLOUD_PROJECT` with Application Default Credentials or `GOOGLE_APPLICATION_CREDENTIALS` pointing to a local service-account file. The Gemini model can be set with `CAMPUSMACROS_GEMINI_MODEL`. OpenAI is also supported with `OPENAI_API_KEY`. Set `CAMPUSMACROS_LLM_PROVIDER` to `gemini` or `openai` to choose explicitly.

Generate a separate random `CAMPUSMACROS_CHAT_ACCESS_TOKEN` shared with a trusted server caller. Keep provider credentials and this access token on the server. For an app deployment, the authenticated application backend should call this route on behalf of each user.

## Chat API

`POST /v1/chat` requires `Authorization: Bearer <server access token>` and a JSON body with `message`. A caller may pass numeric `goals` and up to eight recent `history` entries with `role` and `content`. The calling service owns the history it sends.

The response contains `reply`, an optional `draft`, and `sources` for explicit provenance requests. The planner builds portions and totals from database nutrition. A campus-area draft returns `hall_options` with one result for each hall checked. Each result contains a matching plan or an availability status. The route responds with `400` for invalid input, `401` for invalid authorization, `503` when the service is unconfigured, or `502` when the model call fails.

## Nutrition review

Run `python review_nutrition.py prepare` to check up to eight dishes. It tries USDA before requesting a web estimate. Run `python review_nutrition.py pending` to inspect proposals and their evidence. Record a decision with `python review_nutrition.py review <dish-id> approved` or `rejected`. Only approved web estimates enter menu nutrition and the planner.

# CampusMacros

**CampusMacros helps Cornell students eat to their goals: live dining hall menus with nutrition, plus an AI assistant that builds meals for a calorie target.**

## Links

- **iOS app:** this repository (the root folder)
- **Backend:** this repository, in [`Backend/`](Backend/)
- _Other repositories: to be added, if any_

## Screenshots

_To be added: screenshots of the app's main features._

## Description

CampusMacros helps Cornell students plan dining hall meals around their nutrition goals. It shows live menus and hours for every dining hall, with calories, protein, carbs, and fat for each dish, drawn from USDA data or web searches. A Gemini-powered chatbot answers nutrition questions and builds balanced meals from the day's menus to fit a user's calorie and protein targets, and users can save those meals to their account.

## How CampusMacros meets the requirements

### iOS

_To be added._

### Backend

1. **Routes:** The Flask API has 13 routes, including `GET /api/halls/` for dining halls, `POST /api/chat/` for the Gemini chatbot, and `DELETE /api/meal-plans/<id>/` for deleting a saved meal plan.
2. **Database tables and relationships:** The SQLite database has 8 tables, with one-to-many relationships such as users to meal plans and dining halls to menus. Meal plans and foods have a many-to-many relationship through a `meal_plan_items` table that also stores servings.
3. **API specification:** [`Backend/README.md`](Backend/README.md) documents every route with its request body, an example response, whether it needs login, and its error codes.

## Early design sketch

The first API design, before the backend was built. The final routes and tables are documented in [`Backend/README.md`](Backend/README.md).

<img width="1608" height="1257" alt="Early CampusMacros API design sketch" src="https://github.com/user-attachments/assets/e0151d1f-445e-406c-a6b8-b4f76f025254" />

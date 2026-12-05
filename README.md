# CampusMacros

**CampusMacros helps Cornell students eat to their goals: live dining hall menus with nutrition, plus an AI assistant that builds meals for a calorie target.**

## Contents

- [Screenshots](#screenshots)
- [Description](#description)
- [How CampusMacros meets the requirements](#how-campusmacros-meets-the-requirements)
- [Early design sketch](#early-design-sketch)

## Screenshots

### App

<p>
  <img src="screenshots/app/1-home-dark.png" width="200" alt="Home in dark mode with today's progress and recommended dishes" />
  <img src="screenshots/app/2-menus.png" width="200" alt="Dining halls filtered by campus" />
  <img src="screenshots/app/3-plate.png" width="200" alt="Today's plate" />
  <img src="screenshots/app/4-profile.png" width="200" alt="Profile with presets, daily goals, and appearance" />
</p>

### Assistant

<p align="center">
  <a href="https://youtube.com/shorts/duKoxSQcOm4">
    <img src="screenshots/assistant/assistant-demo.png" width="300" alt="Watch the assistant demo on YouTube" />
  </a>
  <br />
  <a href="https://youtube.com/shorts/duKoxSQcOm4"><b>▶ Watch the assistant demo</b></a>
</p>

<p>
  <img src="screenshots/assistant/1-north-breakfast.png" width="200" alt="Assistant building a North Campus breakfast" />
  <img src="screenshots/assistant/2-west-lunch.png" width="200" alt="Assistant comparing West Campus lunches" />
  <img src="screenshots/assistant/3-north-dinner.png" width="200" alt="Assistant building a North Campus dinner" />
  <img src="screenshots/assistant/4-dinner-plans.png" width="200" alt="Assistant dinner plans with Add to plate and Save" />
</p>

## Description

CampusMacros helps Cornell students plan dining hall meals around their nutrition goals. It shows live menus and hours for every dining hall, with calories, protein, carbs, and fat for each dish, drawn from USDA data or web searches. A Gemini-powered chatbot answers nutrition questions and builds balanced meals from the day's menus to fit a user's calorie and protein targets, and users can save those meals to their account.

## How CampusMacros meets the requirements

### iOS

1. **Multiple navigable screens:** Built with SwiftUI, featuring multiple navigable screens including the Home screen, Menus tab, and Profile page.
2. **Scrollable views:** Incorporates vertically scrollable views across dining hall lists and menu breakdowns to easily browse campus dining options alongside their nutritional values.
3. **Networking integration with backend API:** Utilizes `@Observable` view models and Swift `async/await` networking (`MenuService`) to consume data from the Flask API endpoints (such as dining halls and the AI chatbot), supporting custom campus filtering for updates.

### Backend

The backend is documented in the [CampusMacros backend documentation](https://drive.google.com/drive/folders/1WGBvdb-qCQr9yWbRTjpP1YXDGqFa9C_8?usp=sharing).

1. **Routes:** The Flask API has [13 routes]([https://docs.google.com/document/d/1FpQpZyW8lRF3-KqxGEpuikZHpugInWp_hACGfSF9k0U/edit?usp=sharing](https://drive.google.com/drive/folders/1WGBvdb-qCQr9yWbRTjpP1YXDGqFa9C_8?usp=sharing)), including `GET /api/halls/` for dining halls, `POST /api/chat/` for the Gemini chatbot, and `DELETE /api/meal-plans/<id>/` for deleting a saved meal plan.
2. **Database tables and relationships:** The SQLite database has [8 tables](https://drive.google.com/drive/folders/1WGBvdb-qCQr9yWbRTjpP1YXDGqFa9C_8?usp=sharing), with one-to-many relationships such as users to meal plans and dining halls to menus. Meal plans and foods have a many-to-many relationship through a `meal_plan_items` table that also stores servings.
3. **API specification:** The [backend documentation](https://drive.google.com/drive/folders/1WGBvdb-qCQr9yWbRTjpP1YXDGqFa9C_8?usp=sharing) covers every route with its request body, an example response, whether it needs login, and its error codes.

## Early design sketch

The first API design, before the backend was built. The final routes and tables are in the [backend documentation](https://docs.google.com/document/d/1FpQpZyW8lRF3-KqxGEpuikZHpugInWp_hACGfSF9k0U/edit?usp=sharing).

<img width="1608" height="1257" alt="Early CampusMacros API design sketch" src="https://github.com/user-attachments/assets/e0151d1f-445e-406c-a6b8-b4f76f025254" />

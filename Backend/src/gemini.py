"""Everything that talks to the Gemini API lives in this file."""

import json
import logging
import os

from google import genai
from google.genai import types

MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.1-flash-lite"
TIMEOUT_MS = 60_000

SEARCH_INSTRUCTIONS = """Use Google Search to find the calories, protein, carbohydrates and fat
in one typical serving of the food the user names. Prefer the product's own nutrition label,
a restaurant's nutrition page, or a nutrition database.

Reply with JSON only, in this shape:
{"found": true, "serving": "3 pieces (85 g)", "calories": 210, "protein": 12, "carbs": 18, "fat": 9}

Calories are in kcal and the other values are in grams for the serving you list.
If the text is not a specific food, or you cannot find reliable numbers, reply {"found": false}."""

api_key = os.environ.get("GEMINI_API_KEY")
client = None
if api_key:
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))


class GeminiError(Exception):
    pass


def ask_gemini(contents, config):
    if client is None:
        raise GeminiError("The chatbot is not set up. Add GEMINI_API_KEY to the server's environment.")
    try:
        return client.models.generate_content(model=MODEL, contents=contents, config=config)
    except Exception:
        logging.exception("Gemini request failed")
        raise GeminiError("Couldn't get a response from Gemini. Please try again.")


def chat(messages, instructions, tools):
    """
    Sends a conversation to Gemini and returns its reply text.

    `messages` is a list like [{"role": "user", "content": "..."}, {"role": "assistant", ...}].
    `tools` are plain Python functions. The SDK reads their type hints and docstrings, lets
    Gemini call them as many times as it needs, and only returns once Gemini has answered.
    """
    contents = []
    for message in messages:
        role = "model" if message["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part(text=message["content"])]))

    config = types.GenerateContentConfig(
        system_instruction=instructions,
        tools=tools,
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=6),
    )
    response = ask_gemini(contents, config)
    if not response.text:
        raise GeminiError("Gemini returned an empty reply. Please try again.")
    return response.text.strip()


def search_nutrition(food_name):
    """
    Asks Gemini to search the web for a food's nutrition.
    Returns a dict with serving, calories, protein, carbs, fat, source and source_name,
    or None if nothing reliable was found.
    """
    config = types.GenerateContentConfig(
        system_instruction=SEARCH_INSTRUCTIONS,
        tools=[types.Tool(google_search=types.GoogleSearch())],
        temperature=0,
    )
    response = ask_gemini(food_name, config)

    # Without search results, the numbers would come from the model's memory, so we skip them.
    websites = search_result_titles(response)
    if not websites:
        return None

    data = read_json(response.text)
    if data is None or data.get("found") is not True:
        return None
    return {
        "serving": data.get("serving"),
        "calories": data.get("calories"),
        "protein": data.get("protein"),
        "carbs": data.get("carbs"),
        "fat": data.get("fat"),
        "source": "ai",
        "source_name": "Web search: " + ", ".join(websites[:3]),
    }


def search_result_titles(response):
    if not response.candidates:
        return []
    metadata = response.candidates[0].grounding_metadata
    if metadata is None or not metadata.grounding_chunks:
        return []
    titles = []
    for chunk in metadata.grounding_chunks:
        if chunk.web and chunk.web.title and chunk.web.title not in titles:
            titles.append(chunk.web.title)
    return titles


def read_json(text):
    """Reads Gemini's JSON reply, which sometimes comes wrapped in a ```json code block."""
    text = (text or "").strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return data

# everything that talks to the Gemini API

import json
import logging
import os

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

# reads the keys from Backend/.env when the server runs without Docker
load_dotenv()

MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.1-flash-lite"
TIMEOUT_MS = 60_000
MAX_TOOL_CALLS = 10

# Gemini skips Google Search when asked for JSON, so the web search takes two steps
# first a plain question with search turned on, then a second call that turns the answer into JSON
SEARCH_QUESTION = ("What are the calories, protein, carbohydrates and fat in one serving of {food}? "
                   "Include the serving size and cite your sources.")

CONVERT_INSTRUCTIONS = """You turn a nutrition answer into JSON. Reply with exactly one JSON object in this shape:
{"found": true, "serving": "3 pieces (85 g)", "calories": 210, "protein": 12, "carbs": 18, "fat": 9}

Use kcal for calories and grams for the rest, for one serving. If the answer lists several products,
use the one that best matches the requested food, or the first one listed. If it gives a range, use
a value in the middle. If the answer does not give a serving size and all four values, reply
{"found": false}."""

# one call estimates a whole menu, which is how dishes get numbers before anyone opens them
PREDICT_INSTRUCTIONS = """You estimate nutrition for one typical dining-hall serving of each food.
Reply with exactly one JSON object in this shape:
{"items": [
  {"id": "the id you were given", "serving": "1 piece (140 g)", "calories": 230, "protein": 35, "carbs": 2, "fat": 9}
]}

Rules:
- Include one item for every food in the request.
- Copy each id exactly as given.
- calories are kcal. protein, carbs, and fat are grams.
- Use a realistic dining-hall serving of that dish. If you are unsure, still give your best estimate."""

# Gemini sometimes answers 500 or 503 when it's overloaded, so those requests are retried up to two more times
# a 429 means the quota is used up, so it isn't retried
RETRIES = types.HttpRetryOptions(attempts=3, initial_delay=1.0, http_status_codes=[500, 503])

api_key = os.environ.get("GEMINI_API_KEY")
client = None
if api_key:
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS, retry_options=RETRIES))


class GeminiError(Exception):
    # raised when Gemini can't answer, with a message the app can show
    pass


def ask_gemini(contents, config):
    # sends one request to Gemini and turns any failure into a GeminiError with a readable message
    if client is None:
        raise GeminiError("The chatbot is not set up. Add GEMINI_API_KEY to the server's environment.")
    try:
        return client.models.generate_content(model=MODEL, contents=contents, config=config)
    except errors.APIError as error:
        logging.warning("Gemini returned %s %s", error.code, error.status)
        if error.code == 429:
            raise GeminiError("Gemini's free quota is used up for now. Please try again in a minute.")
        raise GeminiError("Gemini couldn't answer right now. Please try again.")
    except Exception:
        logging.exception("Gemini request failed")
        raise GeminiError("Couldn't reach Gemini. Please try again.")


def chat(messages, instructions, tools):
    # sends the conversation to Gemini and returns its reply text
    # messages is a list like [{"role": "user", "content": "..."}, {"role": "assistant", ...}]
    # tools are plain Python functions that the SDK lets Gemini call as many times as it needs before it answers
    contents = []
    for message in messages:
        role = "model" if message["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part(text=message["content"])]))

    config = types.GenerateContentConfig(
        system_instruction=instructions,
        tools=tools,
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=MAX_TOOL_CALLS),
    )
    response = ask_gemini(contents, config)

    # Gemini can use up its tool calls before it writes an answer
    # so it gets one more turn with tools turned off, using what the tools already returned
    if not response.text and response.automatic_function_calling_history:
        config.tool_config = types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="NONE"))
        response = ask_gemini(response.automatic_function_calling_history, config)

    if not response.text:
        raise GeminiError("Gemini returned an empty reply. Please try again.")
    return response.text.strip()


def search_nutrition(food_name):
    # asks Gemini to search the web for a food's nutrition
    # returns a dict with the serving, macros, and sources, or None if nothing reliable was found
    search_config = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())])
    answer = ask_gemini(SEARCH_QUESTION.format(food=food_name), search_config)

    websites = search_result_titles(answer)
    if not websites or not answer.text:
        return None  # without search results the numbers would come from the model's memory

    convert_config = types.GenerateContentConfig(
        system_instruction=CONVERT_INSTRUCTIONS,
        temperature=0,
        response_mime_type="application/json",
    )
    converted = ask_gemini(f"Requested food: {food_name}\n\nAnswer:\n{answer.text}", convert_config)
    data = read_json(converted.text)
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


def predict_macros(foods):
    # asks Gemini to estimate calories, protein, carbs, and fat for each food
    # foods is a list of {"id", "name"} dicts
    # returns the estimated items, or raises GeminiError when Gemini can't answer
    if not foods:
        return []
    config = types.GenerateContentConfig(
        system_instruction=PREDICT_INSTRUCTIONS,
        temperature=0,
        response_mime_type="application/json",
    )
    response = ask_gemini("Foods:\n" + json.dumps(foods), config)
    data = read_json(response.text)
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return [item for item in data["items"] if isinstance(item, dict)]
    if isinstance(data, dict) and "calories" in data:
        return [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    raise GeminiError("Gemini couldn't estimate nutrition. Please try again.")


def search_result_titles(response):
    # returns the names of the websites Gemini's Google Search used, without repeats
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
    # reads Gemini's JSON reply, which sometimes comes wrapped in a ```json code block
    text = (text or "").strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return data

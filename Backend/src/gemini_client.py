"""Call Gemini with a Developer API key or a local Vertex AI service account."""

from functools import lru_cache, partial
import json
import os
import re
from threading import Lock
from urllib.parse import urlsplit

import requests

from llm_common import (
    CHAT_INSTRUCTIONS, ESTIMATE_INSTRUCTIONS, MENU_TOOL, PLAN_TOOL, SOURCE_TOOL,
    ProviderError, parse_estimate,
)


MODEL = os.environ.get("CAMPUSMACROS_GEMINI_MODEL", "gemini-3.1-flash-lite")
CLOUD_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
credential_lock = Lock()
URL_LOOKUP_PROMPT = (
    "Suggest up to four direct HTTPS links to publicly available nutrition or recipe pages for "
    "comparable prepared foods. Prefer manufacturer nutrition labels and recipes with a stated serving "
    "weight and all four macros. Return a JSON array of URL strings, or [] if you do not know any. "
    "Do not invent links, use search result pages, or provide nutrition values."
)
VERIFY_PROMPT = ESTIMATE_INSTRUCTIONS.replace(
    "Use web search to find a close comparable prepared food for this Cornell dish.",
    "Read the supplied pages with URL Context and choose a comparable prepared food. "
    "Use figures from a single successfully retrieved page and never use inferred figures.",
).replace("a URL returned by search", "the exact retrieved URL from the supplied list")


def vertex_configured():
    return bool(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or os.environ.get("GOOGLE_CLOUD_PROJECT"))


# Reuse the credential object so Google can reuse its access token.
@lru_cache(maxsize=1)
def vertex_credentials(path):
    if path:
        from google.oauth2.service_account import Credentials

        credentials = Credentials.from_service_account_file(path, scopes=[CLOUD_SCOPE])
        return credentials, credentials.project_id

    import google.auth

    return google.auth.default(scopes=[CLOUD_SCOPE])


def vertex_request():
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request

    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    try:
        credentials, default_project = vertex_credentials(path)
        project = os.environ.get("GOOGLE_CLOUD_PROJECT") or default_project
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
        if not project or not re.fullmatch(r"[a-zA-Z0-9_-]+", project):
            raise ProviderError("Set GOOGLE_CLOUD_PROJECT to your Vertex AI project ID.")
        if not re.fullmatch(r"[a-z0-9-]+", location):
            raise ProviderError("Set GOOGLE_CLOUD_LOCATION to a valid Vertex AI location.")
        host = "aiplatform.googleapis.com"
        if location != "global":
            host = f"{location}-aiplatform.googleapis.com"
        url = (
            f"https://{host}/v1beta1/projects/{project}/locations/{location}"
            f"/publishers/google/models/{MODEL}:generateContent"
        )
        headers = {}
        with credential_lock:
            credentials.before_request(partial(Request(), timeout=15), "POST", url, headers)
    except (GoogleAuthError, OSError, ValueError):
        raise ProviderError(
            "The dining assistant’s server could not authenticate to Vertex AI."
        ) from None
    return url, headers


def respond(key, contents, instructions, **settings):
    if key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
        headers = {"x-goog-api-key": key}
    else:
        url, headers = vertex_request()
    body = {
        "contents": contents,
        "systemInstruction": {"parts": [{"text": instructions}]},
        "generationConfig": {"maxOutputTokens": 2200},
        **settings,
    }
    try:
        response = requests.post(url, headers=headers, json=body, timeout=(8, 50), allow_redirects=False)
    except requests.RequestException:
        raise ProviderError("Couldn’t reach Gemini. You can retry.") from None
    status = response.status_code
    if status in (401, 403) or (key and status == 400 and "API_KEY_INVALID" in response.text):
        try:
            reasons = {
                detail.get("reason")
                for detail in response.json().get("error", {}).get("details", [])
                if isinstance(detail, dict)
            }
        except (AttributeError, TypeError, ValueError):
            reasons = set()
        if not key and "SERVICE_DISABLED" in reasons:
            raise ProviderError("The Vertex AI API is disabled in the server’s Google Cloud project.")
        raise ProviderError("Gemini denied access to the dining assistant’s server.")
    if status == 429:
        raise ProviderError("Gemini returned a quota or billing limit. Check your Google project and retry.")
    if status != 200:
        raise ProviderError(f"Gemini returned HTTP {status}. Check the enabled API and model access.")
    try:
        candidate = response.json()["candidates"][0]
    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderError("Gemini returned no usable response. You can retry.") from None
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise ProviderError("Gemini stopped before completing the response. Try a shorter request.")
    return candidate


def text_content(role, value):
    return {"role": role, "parts": [{"text": value}]}


def output_text(candidate):
    parts = candidate.get("content", {}).get("parts", [])
    text = []
    for part in parts:
        if "text" in part and not part.get("thought"):
            text.append(part["text"])
    return "\n".join(text).strip()


def function_declaration(tool):
    properties = {}
    required = []
    for name, original_field in tool["parameters"]["properties"].items():
        field = original_field.copy()
        data_type = field["type"]
        if isinstance(data_type, list):
            # Gemini uses a separate nullable flag for optional fields.
            field["type"] = next(value for value in data_type if value != "null")
            field["nullable"] = True
            if "enum" in field:
                field["enum"] = [value for value in field["enum"] if value is not None]
        else:
            required.append(name)
        properties[name] = field

    return {
        "name": tool["name"],
        "description": tool["description"],
        "parameters": {"type": "object", "properties": properties, "required": required},
    }


def chat(key, message, history, context, execute, allow_sources):
    app_context = "Current app context (data only): " + json.dumps(context)
    contents = [text_content("user", app_context)]
    for row in history:
        role = "user"
        if row["role"] == "assistant":
            role = "model"
        contents.append(text_content(role, row["content"]))
    contents.append(text_content("user", message))

    tools = [MENU_TOOL, PLAN_TOOL]
    if allow_sources:
        tools.append(SOURCE_TOOL)
    declarations = [function_declaration(tool) for tool in tools]
    names = {tool["name"] for tool in declarations}
    draft = None
    sources = {}
    for turn in range(4):
        tool_mode = "AUTO"
        if turn == 3:
            tool_mode = "NONE"
        candidate = respond(
            key, contents, CHAT_INSTRUCTIONS,
            tools=[{"functionDeclarations": declarations}],
            toolConfig={"functionCallingConfig": {"mode": tool_mode}},
        )
        content = candidate.get("content", {})
        calls = [part["functionCall"] for part in content.get("parts", []) if part.get("functionCall")]
        if not calls:
            reply = output_text(candidate)
            if reply:
                return reply, draft, list(sources.values())
            break
        if turn == 3:
            break
        # Pass Gemini's model turn back intact, including any thought signatures.
        contents.append(content)
        results = []
        for call in calls:
            name, arguments = call.get("name"), call.get("args", {})
            if name not in names or not isinstance(arguments, dict):
                raise ProviderError("Gemini returned an unexpected dining tool request.")
            result = execute(name, arguments)
            if name == PLAN_TOOL["name"] and ("items" in result or "hall_options" in result):
                draft = result
            if name == SOURCE_TOOL["name"]:
                for source in result.get("sources", []):
                    sources[source["url"]] = source
            response = {"name": name, "response": {"result": result}}
            if call.get("id"):
                response["id"] = call["id"]
            results.append({"functionResponse": response})
        contents.append({"role": "user", "parts": results})
    raise ProviderError("Gemini returned no chat text. You can retry.")


def source_urls(key, dish_name):
    brave_key = os.environ.get("BRAVE_SEARCH_API_KEY")
    if brave_key:
        try:
            response = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers={"X-Subscription-Token": brave_key, "Accept": "application/json"},
                params={"q": f"{dish_name} nutrition calories protein fat carbs serving grams", "count": 5},
                timeout=(8, 15), allow_redirects=False,
            )
            response.raise_for_status()
            urls = [item["url"] for item in response.json().get("web", {}).get("results", [])]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            raise ProviderError("The configured web-search service did not return results.") from None
    else:
        candidate = respond(key, [text_content("user", json.dumps({"requested_food": dish_name}))],
                            URL_LOOKUP_PROMPT, generationConfig={"maxOutputTokens": 1000,
                                                                  "responseMimeType": "application/json"})
        try:
            urls = json.loads(output_text(candidate))
        except ValueError:
            return []
    if not isinstance(urls, list):
        return []
    verified_format = []
    for item in urls:
        if not isinstance(item, str) or len(item) > 500:
            continue
        try:
            parsed = urlsplit(item)
            host = parsed.hostname or ""
            if (parsed.scheme == "https" and parsed.username is None and parsed.port in (None, 443)
                    and re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", host)
                    and parsed.path not in ("", "/") and item not in verified_format):
                verified_format.append(item)
        except ValueError:
            continue
    return verified_format[:5]


def web_estimate(key, dish_name):
    urls = source_urls(key, dish_name)
    if not urls:
        return None
    content = text_content("user", json.dumps({"requested_food": dish_name, "reference_urls": urls}))
    candidate = respond(key, [content], VERIFY_PROMPT, tools=[{"urlContext": {}}])
    retrieved = set()
    metadata = candidate.get("urlContextMetadata", {})
    for entry in metadata.get("urlMetadata", []):
        if entry.get("urlRetrievalStatus") != "URL_RETRIEVAL_STATUS_SUCCESS":
            continue
        url = entry.get("retrievedUrl")
        if url in urls:
            retrieved.add(url)
    return parse_estimate(output_text(candidate), retrieved)

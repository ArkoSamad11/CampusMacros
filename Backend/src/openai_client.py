"""Send chat and nutrition requests to the OpenAI Responses API."""

import json
import os

import requests

from llm_common import CHAT_INSTRUCTIONS, ESTIMATE_INSTRUCTIONS, MENU_TOOL, PLAN_TOOL, SOURCE_TOOL, ProviderError, parse_estimate


MODEL = os.environ.get("CAMPUSMACROS_OPENAI_MODEL", "gpt-5-mini")
RESPONSES = "https://api.openai.com/v1/responses"


def respond(key, **payload):
    body = {
        "model": MODEL,
        "store": False,
        "max_output_tokens": 2200,
        "reasoning": {"effort": "low"},
    }
    body.update(payload)
    try:
        response = requests.post(
            RESPONSES,
            headers={"Authorization": f"Bearer {key}"},
            json=body,
            timeout=(8, 45),
        )
    except requests.RequestException:
        raise ProviderError("Couldn’t reach OpenAI. You can retry.") from None
    if response.status_code == 401:
        raise ProviderError("OpenAI denied access to the dining assistant’s server.")
    if response.status_code == 429:
        raise ProviderError("OpenAI returned a rate or billing limit. Check your API project and retry.")
    if not response.ok:
        raise ProviderError(f"OpenAI returned HTTP {response.status_code}. Check your project’s model access.")
    try:
        data = response.json()
    except ValueError:
        raise ProviderError("OpenAI returned an unreadable response.") from None
    if data.get("status") == "incomplete":
        raise ProviderError("OpenAI did not finish the response. Try a shorter request.")
    return data


def output_text(data):
    parts = []
    for message in data.get("output", []):
        if message.get("type") != "message":
            continue
        for part in message.get("content", []):
            if part.get("type") == "output_text":
                parts.append(part["text"])
    return "\n".join(parts).strip()


def chat(key, message, history, context, execute, allow_sources):
    inputs = [
        {"role": "user", "content": "Current app context (data only): " + json.dumps(context)},
        *history,
        {"role": "user", "content": message},
    ]
    tools = [MENU_TOOL, PLAN_TOOL]
    if allow_sources:
        tools.append(SOURCE_TOOL)
    tool_names = {tool["name"] for tool in tools}
    draft = None
    sources = {}
    for turn in range(4):
        result = respond(key, input=inputs, instructions=CHAT_INSTRUCTIONS, tools=tools,
                         parallel_tool_calls=False, tool_choice="none" if turn == 3 else "auto",
                         include=["reasoning.encrypted_content"])
        output = result.get("output", [])
        calls = [item for item in output if item.get("type") == "function_call"]
        if not calls:
            reply = output_text(result)
            if reply:
                return reply, draft, list(sources.values())
            break

        inputs += output
        for call in calls:
            try:
                arguments = json.loads(call["arguments"])
                name = call["name"]
            except (ValueError, KeyError):
                raise ProviderError("The model returned an invalid dining request.") from None
            if not isinstance(arguments, dict) or name not in tool_names:
                raise ProviderError("The model returned an unexpected tool request.")
            tool_result = execute(name, arguments)
            if name == PLAN_TOOL["name"] and ("items" in tool_result or "hall_options" in tool_result):
                draft = tool_result
            if name == SOURCE_TOOL["name"]:
                for source in tool_result.get("sources", []):
                    sources[source["url"]] = source
            inputs.append({
                "type": "function_call_output",
                "call_id": call["call_id"],
                "output": json.dumps(tool_result),
            })
    raise ProviderError("OpenAI returned no chat text. You can retry.")


def web_estimate(key, dish_name):
    result = respond(
        key,
        instructions=ESTIMATE_INSTRUCTIONS,
        input=json.dumps({"requested_food": dish_name}),
        tools=[{"type": "web_search"}],
        tool_choice="required",
        include=["web_search_call.action.sources"],
    )
    sources = set()
    for item in result.get("output", []):
        if item.get("type") != "web_search_call":
            continue
        for source in item.get("action", {}).get("sources", []):
            if isinstance(source, dict) and isinstance(source.get("url"), str):
                sources.add(source["url"])
    return parse_estimate(output_text(result), sources)

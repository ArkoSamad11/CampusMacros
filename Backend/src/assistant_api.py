"""Authenticated server-to-server entry point for the dining assistant."""

import os
from hmac import compare_digest

from flask import jsonify, request

from assistant import cleaned_goals, llm_provider, run_assistant
from llm_common import ProviderError


def validated_history(history):
    error = "History can contain up to eight user or assistant messages."
    if not isinstance(history, list) or len(history) > 8:
        raise ValueError(error)

    messages = []
    for row in history:
        if not isinstance(row, dict):
            raise ValueError(error)
        role = row.get("role")
        if role not in ("user", "assistant"):
            raise ValueError(error)
        content = row.get("content")
        if not isinstance(content, str) or not 1 <= len(content) <= 6000:
            raise ValueError(error)
        messages.append({"role": role, "content": content})
    return messages


def chat():
    token = os.environ.get("CAMPUSMACROS_CHAT_ACCESS_TOKEN")
    if not token:
        return jsonify(error="The dining assistant API is disabled on this server."), 503
    auth = request.headers.get("Authorization", "").encode("utf-8")
    if not compare_digest(auth, ("Bearer " + token).encode("utf-8")):
        return jsonify(error="Valid assistant API authorization is required."), 401

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("message"), str):
        return jsonify(error="Enter a chat message."), 400
    message = body["message"].strip()
    if not 1 <= len(message) <= 1500:
        return jsonify(error="Use a message of 1–1,500 characters."), 400
    try:
        history = validated_history(body.get("history", []))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    try:
        goals = cleaned_goals(body.get("goals", {}))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    try:
        connection = llm_provider()
    except ProviderError as exc:
        return jsonify(error=str(exc)), 503
    try:
        reply, draft, sources = run_assistant(message, goals, history, connection)
    except ProviderError as exc:
        return jsonify(error=str(exc)), 502
    return jsonify(reply=reply, draft=draft, sources=sources)

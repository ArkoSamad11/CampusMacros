"""Authenticated server-to-server entry point for the dining assistant."""

import os
from hmac import compare_digest
from time import time

from flask import jsonify, request

from api_v1 import current_account, sign_plan_draft
from assistant import cleaned_goals, llm_provider, run_assistant
from db import Account, db
from dining import menu_sync_status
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


def reserve_chat(account_id):
    minute = int(time()) // 60
    same_minute = Account.chat_window == minute
    updated = Account.query.filter_by(id=account_id).filter(
        db.or_(Account.chat_window != minute, Account.chat_count < 20)
    ).update({
        Account.chat_window: minute,
        Account.chat_count: db.case((same_minute, Account.chat_count + 1), else_=1),
    }, synchronize_session=False)
    db.session.commit()
    return updated == 1


def chat():
    account = current_account()
    if account is None:
        token = os.environ.get("CAMPUSMACROS_CHAT_ACCESS_TOKEN")
        auth = request.headers.get("Authorization", "").encode("utf-8")
        if not token or not compare_digest(auth, ("Bearer " + token).encode("utf-8")):
            return jsonify(error="Sign in to chat."), 401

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
    account_id = account.id if account else None
    if account_id is not None and not reserve_chat(account_id):
        return jsonify(error="Chat limit reached. Try again in a minute."), 429
    try:
        reply, draft, sources = run_assistant(message, goals, history, connection, feed_status=menu_sync_status())
    except ProviderError as exc:
        return jsonify(error=str(exc)), 502
    if account_id is not None and draft:
        if "items" in draft:
            draft["save_token"] = sign_plan_draft(draft, account_id, message)
        for option in draft.get("hall_options", []):
            plan = option.get("plan")
            if plan:
                plan["save_token"] = sign_plan_draft(plan, account_id, message)
    return jsonify(reply=reply, draft=draft, sources=sources)

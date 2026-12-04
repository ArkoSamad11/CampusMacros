# passwords and login sessions, where the app sends its session token as "Authorization: Bearer <token>"

import secrets
import time

from flask import request
from werkzeug.security import check_password_hash, generate_password_hash

from db import UserSession, db

SESSION_SECONDS = 24 * 60 * 60


def hash_password(password):
    # returns a salted hash so the password itself is never saved
    return generate_password_hash(password)


def password_matches(user, password):
    # checks a password against the user's saved hash
    return check_password_hash(user.password_digest, password)


def start_session(user):
    # creates a session with new tokens that expire after SESSION_SECONDS
    session = UserSession(
        user_id=user.id,
        session_token=secrets.token_urlsafe(32),
        refresh_token=secrets.token_urlsafe(32),
        expires_at=int(time.time()) + SESSION_SECONDS,
    )
    db.session.add(session)
    db.session.commit()
    return session


def renew_session(refresh_token):
    # gives a session new tokens, or returns None if the refresh token is unknown
    session = UserSession.query.filter_by(refresh_token=refresh_token).first()
    if session is None:
        return None
    session.session_token = secrets.token_urlsafe(32)
    session.refresh_token = secrets.token_urlsafe(32)
    session.expires_at = int(time.time()) + SESSION_SECONDS
    db.session.commit()
    return session


def end_session(session_token):
    # deletes the session, or returns False if the token is unknown
    session = UserSession.query.filter_by(session_token=session_token).first()
    if session is None:
        return False
    db.session.delete(session)
    db.session.commit()
    return True


def bearer_token():
    # returns the token from the "Authorization: Bearer <token>" header, or None
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    return header.removeprefix("Bearer ").strip()


def current_user():
    # returns the logged-in user for this request, or None if the token is missing or expired
    token = bearer_token()
    if not token:
        return None
    session = UserSession.query.filter_by(session_token=token).first()
    if session is None or session.expires_at < time.time():
        return None
    return session.user

"""Authentication and role-based access control helpers for FreshMart."""

from functools import wraps
import secrets
from typing import Any, Callable, Optional

from flask import current_app, g, jsonify, request
from werkzeug.security import check_password_hash

from .db import Database


VALID_ROLES = ("admin", "cashier", "inventory_manager")


def authenticate_user(db: Database, username: str, password: str) -> Optional[tuple[str, dict[str, Any]]]:
    """Verify credentials and issue a persisted session token."""
    clean_username = username.strip()
    if not clean_username or not password:
        return None

    with db.connection() as conn:
        user = db.fetch_one(
            conn,
            "SELECT id, username, full_name, role, password_hash FROM users WHERE username = ?",
            (clean_username,),
        )
        if not user or not check_password_hash(user["password_hash"], password):
            return None

        token = secrets.token_urlsafe(32)
        db.execute(
            conn,
            "INSERT INTO sessions (token, user_id) VALUES (?, ?)",
            (token, user["id"]),
        )
        safe_user = {
            "id": user["id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
        }
        return token, safe_user


def revoke_token(db: Database, token: str) -> None:
    """Revoke an existing session token."""
    if not token:
        return
    with db.connection() as conn:
        db.execute(conn, "DELETE FROM sessions WHERE token = ?", (token,))


def resolve_user_from_token(db: Database, token: str) -> Optional[dict[str, Any]]:
    """Look up the authenticated user for a bearer token."""
    if not token:
        return None
    with db.connection() as conn:
        return db.fetch_one(
            conn,
            """
            SELECT u.id, u.username, u.full_name, u.role
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        )


def get_bearer_token() -> str:
    """Extract Bearer token from the Authorization header."""
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[len("Bearer "):].strip()
    return ""


def roles_required(*allowed_roles: str) -> Callable:
    """Protect a Flask route with authentication and optional role enforcement."""

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            db = current_app.extensions["freshmart_db"]
            token = get_bearer_token()
            user = resolve_user_from_token(db, token)
            if not user:
                return jsonify({"error": "Authentication required."}), 401
            if allowed_roles and user["role"] not in allowed_roles:
                return jsonify({"error": "Access denied for your role."}), 403
            g.current_user = user
            g.auth_token = token
            return fn(*args, **kwargs)

        return wrapper

    return decorator

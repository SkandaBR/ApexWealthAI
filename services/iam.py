"""Lightweight SQLite-backed IAM / RBAC for ApexWealth AI (zero extra dependencies)."""

from __future__ import annotations

import os
import sqlite3
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "investor": {"chat", "catalog", "syndicates", "ioi_own"},
    "advisor": {"chat", "catalog", "syndicates", "ioi_own", "advisor_ui", "tier_override", "evals", "a2a_tasks"},
    "compliance": {"chat", "catalog", "syndicates", "advisor_ui", "evals", "a2a_tasks", "audit_logs"},
    "admin": {"*"},
}

DEFAULT_DEMO_USERS: list[dict[str, str]] = [
    {
        "email": "investor@apexwealth.demo",
        "password": os.getenv("DEMO_INVESTOR_PASSWORD", "investor123"),
        "full_name": "Alex Chen (HNW Engineer)",
        "role": "investor",
        "investor_tier": "Accredited",
    },
    {
        "email": "advisor@apexwealth.demo",
        "password": os.getenv("DEMO_ADVISOR_PASSWORD", "advisor123"),
        "full_name": "Maya Patel (Wealth Advisor)",
        "role": "advisor",
        "investor_tier": "Qualified_Purchaser",
    },
    {
        "email": "compliance@apexwealth.demo",
        "password": os.getenv("DEMO_COMPLIANCE_PASSWORD", "compliance123"),
        "full_name": "Jordan Lee (Compliance Officer)",
        "role": "compliance",
        "investor_tier": "Qualified_Purchaser",
    },
]


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_iam_tables(db_path: Path) -> None:
    """Create users table and seed default demo accounts if empty."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL,
                investor_tier TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        existing = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing == 0:
            conn.executemany(
                """
                INSERT INTO users (email, password_hash, full_name, role, investor_tier, active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                [
                    (
                        u["email"],
                        generate_password_hash(u["password"]),
                        u["full_name"],
                        u["role"],
                        u["investor_tier"],
                    )
                    for u in DEFAULT_DEMO_USERS
                ],
            )
        conn.commit()


def authenticate_user(db_path: Path, email: str, password: str) -> dict[str, Any] | None:
    """Verify email/password and return sanitized user profile (never password_hash)."""
    normalized = email.strip().lower()
    with _connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, email, password_hash, full_name, role, investor_tier, active "
            "FROM users WHERE lower(email) = ?",
            (normalized,),
        ).fetchone()
    if not row or not row["active"]:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "role": row["role"],
        "investor_tier": row["investor_tier"],
    }


def get_current_user() -> dict[str, Any] | None:
    return session.get("user")


def has_role(user: dict[str, Any] | None, allowed_roles: tuple[str, ...]) -> bool:
    if not user:
        return False
    role = user.get("role", "")
    return role == "admin" or role in allowed_roles


def can_override_tier(user: dict[str, Any] | None) -> bool:
    return has_role(user, ("advisor", "compliance", "admin"))


def require_roles(*allowed_roles: str) -> Callable:
    """Decorator enforcing session authentication and RBAC role check."""

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            user = get_current_user()
            is_api = request.path.startswith(("/api/", "/a2a/"))
            if not user:
                if is_api:
                    return jsonify({"error": "Authentication required."}), 401
                return redirect(url_for("login_page", next=request.path))
            if not has_role(user, allowed_roles):
                if is_api:
                    return (
                        jsonify(
                            {
                                "error": (
                                    f"Forbidden: role '{user.get('role')}' lacks access. "
                                    f"Required: {', '.join(allowed_roles)}."
                                )
                            }
                        ),
                        403,
                    )
                return jsonify({"error": "Forbidden: insufficient role permissions."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator

"""Authentication module for demo-vulnerable-app.

⚠️ This file intentionally contains security bugs for the CodeReview AI demo.
Do NOT use any of this code in production.
"""
import hashlib
import sqlite3

DB_PATH = "users.db"


def get_db():
    return sqlite3.connect(DB_PATH)


def hash_password(password: str) -> str:
    # BUG: MD5 is broken for password hashing — use bcrypt/argon2 with a per-user salt.
    return hashlib.md5(password.encode()).hexdigest()


def login(username: str, password: str):
    """Authenticate a user."""
    conn = get_db()
    cur = conn.cursor()

    # BUG: classic SQL injection — username is concatenated directly into the query.
    # An attacker can log in as anyone with: username = "admin' --"
    query = "SELECT id, username, role FROM users WHERE username = '" + username + \
            "' AND password_hash = '" + hash_password(password) + "'"
    cur.execute(query)
    row = cur.fetchone()
    conn.close()

    if row:
        return {"id": row[0], "username": row[1], "role": row[2]}
    return None


def reset_password(username: str, new_password: str) -> bool:
    """Reset a user's password — no auth check, no rate limit."""
    conn = get_db()
    cur = conn.cursor()
    # BUG: missing authorization check — anyone can call this for any user.
    cur.execute(
        "UPDATE users SET password_hash = '" + hash_password(new_password) +
        "' WHERE username = '" + username + "'"
    )
    conn.commit()
    conn.close()
    return True


def create_session_token(user_id: int) -> str:
    # BUG: predictable session token derived only from user id.
    return hashlib.md5(str(user_id).encode()).hexdigest()

"""Utility helpers for demo-vulnerable-app.

⚠️ Contains intentional code-quality bugs for the CodeReview AI demo.
"""
import json
import sqlite3

DB_PATH = "app.db"


def _conn():
    return sqlite3.connect(DB_PATH)


def get_user_with_orders(user_id: int) -> dict:
    """Return a user plus all of their orders. Suffers from N+1 queries."""
    conn = _conn()
    cur = conn.cursor()

    # BUG: no error handling — if the row is missing this raises TypeError below.
    cur.execute(f"SELECT id, name FROM users WHERE id = {user_id}")  # also: SQL injection
    user_row = cur.fetchone()
    user = {"id": user_row[0], "name": user_row[1], "orders": []}

    cur.execute("SELECT id FROM orders WHERE user_id = ?", (user_id,))
    order_ids = [row[0] for row in cur.fetchall()]

    # BUG: classic N+1 — one query per order. Should be a single JOIN.
    for order_id in order_ids:
        cur.execute("SELECT id, total, status FROM orders WHERE id = ?", (order_id,))
        o = cur.fetchone()
        # BUG: another N+1 — items fetched per-order.
        cur.execute("SELECT name, price FROM order_items WHERE order_id = ?", (order_id,))
        items = [{"name": r[0], "price": r[1]} for r in cur.fetchall()]
        user["orders"].append({"id": o[0], "total": o[1], "status": o[2], "items": items})

    # BUG: connection never closed on the error path; should use context manager.
    conn.close()
    return user


def parse_payload(raw: str):
    """Parse a JSON payload — no validation, no error handling."""
    # BUG: json.loads can throw; caller has no way to distinguish bad input.
    data = json.loads(raw)
    # BUG: assumes keys exist.
    return data["user"]["id"], data["user"]["email"]


def calculate_discount(price, quantity, code=None):
    # BUG: off-by-one — for quantity == 10 the customer gets no bulk discount.
    if quantity > 10:
        price = price * 0.9
    if code == "SAVE20":
        price = price * 0.8
    # BUG: returns float without rounding — currency math should use Decimal.
    return price * quantity


def chunk_list(items, size):
    # BUG: infinite loop when size <= 0 (caller could pass 0).
    out = []
    i = 0
    while i < len(items):
        out.append(items[i:i + size])
        i += size
    return out

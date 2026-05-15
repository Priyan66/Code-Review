"""HTTP API for demo-vulnerable-app.

⚠️ Contains intentional security bugs for the CodeReview AI demo.
"""
import os
import subprocess
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

# BUG: hardcoded API key checked into source control.
STRIPE_API_KEY = "sk_test_example_key_do_not_use"
INTERNAL_TOKEN = "example_internal_token"


@app.route("/api/charge", methods=["POST"])
def charge():
    """Charge a customer."""
    # BUG: no authentication on a money-moving endpoint.
    amount = request.json.get("amount")
    customer = request.json.get("customer")

    # BUG: sensitive data logged.
    app.logger.info(f"Charging customer={customer} amount={amount} key={STRIPE_API_KEY}")

    resp = requests.post(
        "https://api.stripe.com/v1/charges",
        headers={"Authorization": f"Bearer {STRIPE_API_KEY}"},
        data={"amount": amount, "customer": customer},
    )
    return jsonify(resp.json())


@app.route("/api/ping", methods=["GET"])
def ping():
    host = request.args.get("host", "localhost")
    # BUG: command injection — `host` is shell-interpolated.
    result = subprocess.check_output(f"ping -c 1 {host}", shell=True)
    return result


@app.route("/api/user/<int:user_id>/profile", methods=["GET"])
def profile(user_id):
    # BUG: IDOR — no check that the authenticated user matches user_id.
    from utils import get_user_with_orders
    return jsonify(get_user_with_orders(user_id))


@app.route("/api/read", methods=["GET"])
def read_file():
    name = request.args.get("name", "")
    # BUG: path traversal — `../../etc/passwd` happily reads any file.
    with open(os.path.join("/var/data", name)) as f:
        return f.read()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

import hmac
import os
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request

import slack
import store
import triage

BASE = Path(__file__).parent


def load_env(path=BASE / ".env"):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip())


def normalize(payload):
    """Accept a Zendesk-style trigger body ({"ticket": {...}}) or a flat one."""
    t = payload.get("ticket", payload)
    requester = t.get("requester") or {}
    org = t.get("organization") or {}
    if isinstance(requester, str):
        requester = {"email": requester}
    if isinstance(org, str):
        org = {"name": org}
    return {
        "external_id": str(t.get("id") or t.get("external_id") or ""),
        "subject": (t.get("subject") or "").strip()[:300],
        "body": (t.get("description") or t.get("body") or "").strip()[:8000],
        "requester": requester.get("name") or requester.get("email") or "",
        "organization": org.get("name", ""),
        "tier": org.get("tier", ""),
        "url": t.get("url", ""),
    }


def create_app(db_path=None, use_claude=None, post_to_slack=slack.post):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", str(BASE / "tickets.db"))
    token = os.environ.get("WEBHOOK_TOKEN", "")

    def db():
        if "db" not in g:
            g.db = store.connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_):
        conn = g.pop("db", None)
        if conn:
            conn.close()

    @app.post("/webhook/ticket")
    def receive():
        if token and not hmac.compare_digest(request.headers.get("X-Webhook-Token", ""), token):
            return jsonify(error="bad token"), 401
        ticket = normalize(request.get_json(silent=True) or {})
        if not ticket["external_id"] or not (ticket["subject"] or ticket["body"]):
            return jsonify(error="ticket needs an id and a subject or description"), 400
        if store.exists(db(), ticket["external_id"]):
            # helpdesks retry webhooks; don't classify or ping Slack twice
            return jsonify(duplicate=True)

        result = triage.classify(ticket["subject"], ticket["body"], ticket["requester"], use_claude)
        escalate = triage.needs_escalation(result, ticket["tier"])
        status = post_to_slack(slack.ticket_message(ticket, result)) if escalate else "not needed"
        store.save(db(), ticket, result, escalate, status)
        return jsonify(result | {"escalated": escalate, "slack": status, "duplicate": False})

    @app.get("/")
    def dashboard():
        only = request.args.get("escalated") == "1"
        return render_template("dashboard.html", tickets=store.recent(db(), only),
                               summary=store.summary_since(db()), escalated_only=only)

    @app.get("/api/summary")
    def summary():
        return jsonify(store.summary_since(db(), int(request.args.get("hours", 24))))

    return app


if __name__ == "__main__":
    load_env()
    create_app().run(debug=True, port=int(os.environ.get("PORT", 5001)))

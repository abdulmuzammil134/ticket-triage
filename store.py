import json
import sqlite3
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT UNIQUE,
    received_at TEXT NOT NULL,
    requester TEXT,
    organization TEXT,
    tier TEXT,
    subject TEXT,
    body TEXT,
    category TEXT,
    urgency TEXT,
    sentiment TEXT,
    effort_score INTEGER,
    summary TEXT,
    suggested_reply TEXT,
    classified_by TEXT,
    escalated INTEGER NOT NULL DEFAULT 0,
    slack_status TEXT
);
"""


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def exists(conn, external_id):
    return conn.execute("SELECT 1 FROM tickets WHERE external_id = ?", (external_id,)).fetchone() is not None


def save(conn, ticket, result, escalated, slack_status):
    cur = conn.execute(
        """INSERT INTO tickets (external_id, received_at, requester, organization, tier, subject, body,
               category, urgency, sentiment, effort_score, summary, suggested_reply, classified_by,
               escalated, slack_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(external_id) DO NOTHING""",
        (ticket["external_id"], datetime.now().isoformat(timespec="seconds"), ticket["requester"],
         ticket["organization"], ticket["tier"], ticket["subject"], ticket["body"],
         result["category"], result["urgency"], result["sentiment"], result["effort_score"],
         result["summary"], result.get("suggested_reply", ""), result["classified_by"],
         int(escalated), slack_status),
    )
    conn.commit()
    return cur.rowcount == 1


def recent(conn, escalated_only=False, limit=200):
    sql = "SELECT * FROM tickets"
    if escalated_only:
        sql += " WHERE escalated = 1"
    return conn.execute(sql + " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def summary_since(conn, hours=24):
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    rows = conn.execute("SELECT * FROM tickets WHERE received_at >= ?", (since,)).fetchall()
    by = lambda field: _count(r[field] for r in rows)  # noqa: E731
    hardest = sorted(rows, key=lambda r: (r["effort_score"], r["id"]), reverse=True)[:5]
    return {
        "total": len(rows),
        "escalated": sum(r["escalated"] for r in rows),
        "by_category": by("category"),
        "by_urgency": by("urgency"),
        "highest_effort": [dict(id=r["id"], organization=r["organization"], effort=r["effort_score"],
                                summary=r["summary"]) for r in hardest],
    }


def _count(values):
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))


def dumps(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False)

"""Daily digest: what came in, what was escalated, and which customers are working hardest.

    python digest.py            print the last 24 hours
    python digest.py --post     also send it to Slack
    python digest.py --hours 72
"""
import argparse
import os
from pathlib import Path

import slack
import store


def build_text(s, hours):
    lines = [f"*Support digest, last {hours}h:* {s['total']} tickets, {s['escalated']} escalated"]
    if s["by_category"]:
        lines.append("By category: " + ", ".join(f"{k} {v}" for k, v in s["by_category"].items()))
    if s["by_urgency"]:
        lines.append("By urgency: " + ", ".join(f"{k} {v}" for k, v in s["by_urgency"].items()))
    high = [t for t in s["highest_effort"] if t["effort"] >= 3]
    if high:
        lines.append("Customers working hardest:")
        lines += [f"- {t['organization'] or 'unknown'} (effort {t['effort']}/5): {t['summary']}" for t in high]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--post", action="store_true")
    args = parser.parse_args()

    db_path = os.environ.get("DB_PATH", str(Path(__file__).parent / "tickets.db"))
    conn = store.connect(db_path)
    text = build_text(store.summary_since(conn, args.hours), args.hours)
    print(text)
    if args.post:
        print(slack.post({"text": text}))


if __name__ == "__main__":
    main()

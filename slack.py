import json
import os
import urllib.request

URGENCY_ICON = {"urgent": ":red_circle:", "high": ":large_orange_circle:", "normal": ":white_circle:", "low": ":white_circle:"}


def ticket_message(ticket, result):
    icon = URGENCY_ICON.get(result["urgency"], "")
    lines = [
        f"{icon} *{result['urgency'].upper()}* · {result['category']} · effort {result['effort_score']}/5 · {result['sentiment']}",
        f"*{ticket['organization'] or 'Unknown account'}*"
        + (f" ({ticket['tier']})" if ticket["tier"] else "")
        + f" — {ticket['requester']}",
        f"> {result['summary']}",
    ]
    if ticket.get("url"):
        lines.append(f"<{ticket['url']}|Open ticket {ticket['external_id']}>")
    return {"text": "\n".join(lines)}


def post(payload, webhook_url=None, timeout=10):
    """Send to a Slack incoming webhook. Returns a short status string for the log."""
    url = webhook_url or os.environ.get("SLACK_WEBHOOK_URL", "")
    if not url:
        print("SLACK_WEBHOOK_URL not set, would have posted:\n" + payload["text"])
        return "skipped (no webhook)"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return f"sent ({res.status})"
    except Exception as exc:
        print(f"Slack post failed: {exc!r}")
        return "failed"

"""Post the sample tickets to a running server, the same way a helpdesk webhook would."""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5001/webhook/ticket"
samples = json.loads((Path(__file__).parent / "samples" / "tickets.json").read_text(encoding="utf-8"))

for payload in samples:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={
        "Content-Type": "application/json",
        "X-Webhook-Token": os.environ.get("WEBHOOK_TOKEN", ""),
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            r = json.load(res)
    except urllib.error.URLError as exc:
        sys.exit(f"Could not reach {url}: {exc}. Is the app running?")
    tid = payload["ticket"]["id"]
    if r.get("duplicate"):
        print(f"{tid}  already received")
    else:
        flag = "-> Slack" if r["escalated"] else ""
        print(f"{tid}  {r['urgency']:<7} {r['category']:<16} effort {r['effort_score']}  {flag}")

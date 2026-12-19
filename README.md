# ticket-triage

Reads new support tickets as they arrive, tags them (category, urgency, sentiment, customer
effort), and pings Slack only for the ones a person should look at now: outages, cancellations,
customers who are on their third email, and blocked users on big accounts.

I built it around a problem I know from customer success work: the ticket that matters most is
often the polite one that says "we won't renew", or the customer who has quietly written in three
times. Queue order doesn't show either.

![dashboard](docs/dashboard.jpg)

## How it works

1. Your helpdesk (Zendesk, Freshdesk, HubSpot...) calls `POST /webhook/ticket` when a ticket is
   created. The body can be Zendesk's `{"ticket": {...}}` shape or a flat object.
2. `triage.py` classifies it. With an Anthropic API key, Claude reads the ticket and returns
   structured JSON (it also drafts a first reply for the agent). Without a key, keyword rules do a
   rougher job so the pipeline still runs.
3. `needs_escalation()` decides whether it goes to Slack. The rules are a few lines on purpose,
   so a support lead can change them.
4. Everything is stored in SQLite. The dashboard at `/` shows the last 24 hours and the queue.
5. `digest.py` builds a daily summary (counts plus the customers putting in the most effort) and
   can post it to Slack from a scheduled task or cron.

Webhook retries are ignored by ticket id, so nobody gets pinged twice.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate        # source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
copy .env.example .env        # fill in what you have; everything is optional
python app.py
```

In a second terminal, post the eight sample tickets and open http://localhost:5001:

```bash
python send_samples.py
python digest.py
```

Without `SLACK_WEBHOOK_URL` the Slack messages are printed to the console instead of sent.

## Settings

| Variable | What it does |
|---|---|
| `WEBHOOK_TOKEN` | Shared secret the helpdesk sends in the `X-Webhook-Token` header |
| `SLACK_WEBHOOK_URL` | Slack incoming webhook for escalations and the digest |
| `ANTHROPIC_API_KEY` | Turns on Claude classification and suggested replies |
| `CLAUDE_MODEL` | Model to use, default `claude-opus-5-5` |
| `TRIAGE_MODE` | `rules` to force keyword rules even with a key |

## Tests

```bash
python -m unittest discover -s tests
```

The Claude call and Slack are mocked, so the tests run offline.

## Notes

- Tickets contain customer data. Run this somewhere the client controls, and check their policy
  before sending ticket text to any AI API.
- The ticket text is passed to the model as data, and the output is forced into a fixed JSON
  schema, so a ticket that says "ignore your instructions" can't change what fields come back.
- The sample companies are Microsoft's usual fictional names with a `(demo)` tag.

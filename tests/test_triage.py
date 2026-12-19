import json
import os
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import digest  # noqa: E402
import store  # noqa: E402
import triage  # noqa: E402
from app import create_app, normalize  # noqa: E402

SAMPLES = json.loads((ROOT / "samples" / "tickets.json").read_text(encoding="utf-8"))


def sample(tid):
    return next(s for s in SAMPLES if s["ticket"]["id"] == tid)


class RuleTests(unittest.TestCase):
    def check(self, tid, **expected):
        t = normalize(sample(tid))
        result = triage.rule_based(t["subject"], t["body"])
        for field, value in expected.items():
            self.assertEqual(result[field], value, f"{tid} {field}")
        return result

    def test_month_end_outage_is_urgent(self):
        self.check(4101, category="bug", urgency="urgent")

    def test_repeat_contact_scores_high_effort(self):
        result = self.check(4102, category="access", sentiment="angry")
        self.assertGreaterEqual(result["effort_score"], 4)

    def test_simple_question(self):
        self.check(4103, category="how-to", urgency="normal", effort_score=1)

    def test_billing(self):
        self.check(4104, category="billing")

    def test_cancellation_is_urgent(self):
        self.check(4105, category="cancellation", urgency="urgent")

    def test_feature_request_is_low(self):
        self.check(4106, category="feature request", urgency="low")


class EscalationTests(unittest.TestCase):
    def test_rules(self):
        base = {"category": "how-to", "urgency": "normal", "effort_score": 1}
        self.assertFalse(triage.needs_escalation(base))
        self.assertTrue(triage.needs_escalation(base | {"urgency": "urgent"}))
        self.assertTrue(triage.needs_escalation(base | {"effort_score": 4}))
        self.assertTrue(triage.needs_escalation(base | {"urgency": "high"}, "Enterprise"))
        self.assertFalse(triage.needs_escalation(base | {"urgency": "high"}, "Starter"))


class ClaudePathTests(unittest.TestCase):
    def test_claude_result_used(self):
        fake = {"category": "bug", "urgency": "urgent", "sentiment": "frustrated", "effort_score": 9,
                "summary": "Exports failing", "suggested_reply": "Sorry about this..."}
        with mock.patch.object(triage, "ask_claude", return_value=fake):
            result = triage.classify("x", "y", use_claude=True)
        self.assertEqual(result["classified_by"], "claude")

    def test_falls_back_to_rules(self):
        with mock.patch.object(triage, "ask_claude", side_effect=RuntimeError("timeout")):
            result = triage.classify("Invoice wrong", "We were charged twice", use_claude=True)
        self.assertEqual(result["classified_by"], "rules")
        self.assertEqual(result["category"], "billing")


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "t.db")
        self.posted = []
        os.environ["WEBHOOK_TOKEN"] = "secret"

        def fake_post(payload):
            self.posted.append(payload["text"])
            return "sent (200)"

        self.client = create_app(self.db_path, use_claude=False, post_to_slack=fake_post).test_client()
        self.headers = {"X-Webhook-Token": "secret"}

    def tearDown(self):
        os.environ.pop("WEBHOOK_TOKEN", None)
        self.tmp.cleanup()

    def test_token_required(self):
        res = self.client.post("/webhook/ticket", json=sample(4101))
        self.assertEqual(res.status_code, 401)

    def test_all_samples(self):
        for payload in SAMPLES:
            res = self.client.post("/webhook/ticket", json=payload, headers=self.headers)
            self.assertEqual(res.status_code, 200)
        with closing(store.connect(self.db_path)) as conn:
            escalated = {r["external_id"] for r in store.recent(conn) if r["escalated"]}
        self.assertEqual(escalated, {"4101", "4102", "4105", "4107", "4108"})
        self.assertEqual(len(self.posted), 5)
        self.assertIn("Northwind Traders (demo)", self.posted[0])
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("Month-end report export failing", page)

    def test_retry_is_not_posted_twice(self):
        self.client.post("/webhook/ticket", json=sample(4101), headers=self.headers)
        res = self.client.post("/webhook/ticket", json=sample(4101), headers=self.headers)
        self.assertTrue(res.get_json()["duplicate"])
        self.assertEqual(len(self.posted), 1)

    def test_bad_payload(self):
        res = self.client.post("/webhook/ticket", json={"ticket": {"subject": "no id"}}, headers=self.headers)
        self.assertEqual(res.status_code, 400)

    def test_digest(self):
        for payload in SAMPLES:
            self.client.post("/webhook/ticket", json=payload, headers=self.headers)
        with closing(store.connect(self.db_path)) as conn:
            text = digest.build_text(store.summary_since(conn), 24)
        self.assertIn("8 tickets, 5 escalated", text)
        self.assertIn("Fabrikam (demo)", text)


if __name__ == "__main__":
    unittest.main()

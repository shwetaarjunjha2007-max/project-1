"""Checks for the Site Truth Check and the Smart Assistant."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from nirmaan.assistant import EXAMPLES, money  # noqa: E402


class FeatureTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.client = create_app(os.path.join(self.folder.name, "test.db")).test_client()

    def tearDown(self):
        self.folder.cleanup()

    def state(self):
        return self.client.get("/api/state").get_json()

    def ask(self, question):
        return self.client.post("/api/ask", json={"question": question}).get_json()

    def rules_found(self):
        return {r["id"]: sorted(f["rule"] for f in r["flags"]) for r in self.state()["trust"]}

    def test_demo_flags_and_scores(self):
        self.assertEqual(self.rules_found(),
                         {1: [], 2: [], 3: ["stall"], 4: ["material", "overtime"], 5: ["stale"]})
        for row in self.state()["trust"]:
            self.assertEqual(row["score"], 100 - sum(f["points"] for f in row["flags"]))

    def test_thresholds_are_editable(self):
        done = self.client.post("/api/action/trust-rules", json={"trust_stall_days": 30})
        self.assertEqual(done.status_code, 200)
        self.assertEqual(self.rules_found()[3], [])
        bad = self.client.post("/api/action/trust-rules", json={"trust_ot_hours": 2})
        self.assertEqual(bad.status_code, 400)

    def test_every_example_is_answered_without_changing_data(self):
        before = self.state()["rules"]["version"]
        for question in EXAMPLES:
            reply = self.ask(question)
            self.assertNotIn("examples", reply, question)
            self.assertTrue(reply["next"], question)
        self.assertEqual(self.state()["rules"]["version"], before)

    def test_answers_use_current_numbers(self):
        first = self.ask("How much budget is left?")["text"]
        self.assertIn(money(self.state()["totals"]["remaining"]), first)
        self.client.post("/api/action/expense", json={"site_id": 1, "item": "Steel", "qty": 500})
        self.assertNotEqual(first, self.ask("How much budget is left?")["text"])

    def test_unknown_question_shows_examples(self):
        self.assertEqual(self.ask("tell me a joke")["examples"], EXAMPLES)


if __name__ == "__main__":
    unittest.main()

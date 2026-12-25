"""Checks for the money rules, the allocation preview and the write safeguards."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from nirmaan.engine import skill_coverage, wage_for  # noqa: E402

RULES = {"standard_hours": 9, "overtime_multiplier": 1.5}
MOVE_DATE = "2026-12-28"


class EngineTest(unittest.TestCase):
    def test_wage_with_overtime(self):
        self.assertEqual(wage_for(900, 9, RULES), 900)
        self.assertEqual(wage_for(900, 11, RULES), 1200)
        self.assertEqual(wage_for(900, 4.5, RULES), 450)

    def test_one_worker_fills_one_slot(self):
        crew = [{"skills": ["Mason", "Painter"]}]
        self.assertEqual(sum(skill_coverage(crew, {"Mason": 1, "Painter": 1}).values()), 1)


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.client = create_app(os.path.join(self.folder.name, "test.db")).test_client()

    def tearDown(self):
        self.folder.cleanup()

    def state(self):
        return self.client.get("/api/state").get_json()

    def free_electricians(self):
        url = f"/api/suggest?site_id=1&skill=Electrician&date={MOVE_DATE}"
        return [w["id"] for w in self.client.get(url).get_json() if w["free"]]

    def test_totals_match_site_rows(self):
        data = self.state()
        self.assertEqual(data["totals"]["budget"], sum(s["budget"] for s in data["sites"]))
        for site in data["sites"]:
            self.assertAlmostEqual(site["spent"],
                                   site["opening_spent"] + site["wages"] + site["materials"], 1)

    def test_preview_saves_nothing_and_stale_confirm_is_refused(self):
        ids = self.free_electricians()
        self.assertEqual(len(ids), 6)
        request = {"worker_ids": ids, "site_id": 1, "date": MOVE_DATE}
        before = self.state()["sites"][0]["crew"]
        preview = self.client.post("/api/preview", json=request).get_json()
        self.assertEqual(self.state()["sites"][0]["crew"], before)
        self.client.post("/api/action/price", json={"item": "Steel", "percent": 12})
        stale = self.client.post("/api/action/move", json={**request, "version": preview["version"]})
        self.assertEqual(stale.status_code, 400)
        fresh = self.client.post("/api/preview", json=request).get_json()
        done = self.client.post("/api/action/move", json={**request, "version": fresh["version"]})
        self.assertEqual(done.status_code, 200)
        self.assertEqual(self.state()["sites"][0]["crew"], before + 6)

    def test_offline_entry_is_applied_once(self):
        data = self.state()
        worker = next(w for w in data["workers"] if w["site_id"] == 1)
        entry = {"client_id": "abc", "type": "attendance", "data": {
            "worker_id": worker["id"], "site_id": 1, "date": "2026-12-24", "hours": 10}}
        for _ in range(2):
            result = self.client.post("/api/sync", json={"entries": [entry]}).get_json()
            self.assertTrue(result["results"][0]["ok"])
        self.assertEqual(self.state()["rules"]["version"], data["rules"]["version"] + 1)

    def test_bad_input_is_rejected(self):
        for name, body in (("expense", {"site_id": 1, "item": "Gold", "qty": 1}),
                           ("delay", {"site_id": 1, "days": "soon"}),
                           ("rules", {"cpi_red": 2, "cpi_green": 1})):
            self.assertEqual(self.client.post(f"/api/action/{name}", json=body).status_code, 400)


if __name__ == "__main__":
    unittest.main()

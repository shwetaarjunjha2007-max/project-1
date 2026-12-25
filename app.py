"""NirmaanOps web server: a small JSON API plus the single-page interface."""
import os
import sqlite3

from flask import Flask, jsonify, render_template, request

from nirmaan import db
from nirmaan.actions import ACTIONS
from nirmaan.allocation import RuleError, apply_move, ripple, suggest
from nirmaan.assistant import answer
from nirmaan.engine import company_metrics, covers, parse, planning_date
from nirmaan.seed import init_database
from nirmaan.trust import trust_report


def create_app(db_path=None):
    app = Flask(__name__)
    path = db_path or os.environ.get("NIRMAAN_DB", "nirmaanops.db")
    init_database(path)

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise RuleError("Invalid request body.")
        return data

    def who(data):
        return str(data.get("who") or "Unknown user")[:40]

    @app.errorhandler(RuleError)
    def rule_error(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(KeyError)
    @app.errorhandler(TypeError)
    @app.errorhandler(ValueError)
    def bad_input(_error):
        return jsonify(error="Missing or invalid input."), 400

    @app.errorhandler(sqlite3.Error)
    def storage_error(_error):
        app.logger.exception("Database error")
        return jsonify(error="The database is busy. Please try again."), 503

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/version")
    def version():
        with db.connect(path) as conn:
            return jsonify(version=db.get_settings(conn)["version"])

    @app.get("/api/state")
    def state():
        """Everything the screens need, computed from one consistent read."""
        with db.connect(path) as conn:
            data = db.snapshot(conn)
            log = [dict(r) for r in conn.execute("SELECT * FROM changelog ORDER BY id DESC LIMIT 100")]
        rules = data["settings"]
        start = planning_date(rules)
        at = {a["worker_id"]: a["site_id"] for a in data["allocations"] if covers(a, start)}
        for worker in data["workers"]:
            worker["site_id"] = at.get(worker["id"])
        result = company_metrics(data)
        result["trust"] = trust_report(data)
        result.update(rules=rules, workers=data["workers"], materials=data["materials"], log=log,
                      plan_date=start.isoformat(), allocations=data["allocations"],
                      expenses=data["expenses"], progress=data["progress"],
                      attendance=sorted(data["attendance"], key=lambda a: a["date"])[-600:])
        return jsonify(result)

    @app.get("/api/suggest")
    def suggestions():
        with db.connect(path) as conn:
            data = db.snapshot(conn)
        return jsonify(suggest(data, int(request.args["site_id"]), request.args["skill"],
                               request.args["date"]))

    @app.post("/api/preview")
    def preview():
        """What-if only: nothing is saved."""
        req = body()
        with db.connect(path) as conn:
            data = db.snapshot(conn)
        after = apply_move(data, req["worker_ids"], req["site_id"], req["date"])
        return jsonify(version=data["settings"]["version"], **ripple(data, after, req["date"]))

    @app.post("/api/ask")
    def ask():
        """Smart Assistant: reads the live data and never changes it."""
        question = body().get("question", "")
        with db.connect(path) as conn:
            data = db.snapshot(conn)
        return jsonify(answer(data, question))

    @app.post("/api/action/<name>")
    def action(name):
        if name not in ACTIONS:
            return jsonify(error="Unknown action."), 404
        req = body()
        with db.connect(path, write=True) as conn:
            ACTIONS[name](conn, who(req), req)
            number = db.bump_version(conn)
        return jsonify(ok=True, version=number)

    @app.post("/api/sync")
    def sync():
        """Offline entries arrive in a batch. Each is applied once, even if re-sent."""
        req = body()
        results = []
        for entry in req.get("entries", [])[:200]:
            client_id = str(entry.get("client_id", ""))[:60]
            try:
                if entry.get("type") not in ("attendance", "expense") or not client_id:
                    raise RuleError("Unsupported entry.")
                with db.connect(path, write=True) as conn:
                    if not conn.execute("SELECT 1 FROM synced_entries WHERE client_id=?",
                                        (client_id,)).fetchone():
                        ACTIONS[entry["type"]](conn, who(req), entry["data"])
                        conn.execute("INSERT INTO synced_entries VALUES (?)", (client_id,))
                        db.bump_version(conn)
                results.append({"client_id": client_id, "ok": True})
            except (RuleError, KeyError, TypeError, ValueError) as error:
                message = str(error) if isinstance(error, RuleError) else "Invalid entry."
                results.append({"client_id": client_id, "ok": False, "error": message})
        return jsonify(results=results)

    @app.post("/api/reset")
    def reset():
        init_database(path, reset=True)
        return jsonify(ok=True)

    return app


if __name__ == "__main__":
    # Listen on the local network so a supervisor's phone can connect during the demo.
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

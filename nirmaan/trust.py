"""Site Truth Check: a Trust Score per site from clear, editable rules. Pure functions only.

A flag means "please verify". It is never evidence that anyone did something wrong.
"""
from datetime import datetime, timedelta

from .engine import money, parse

DEFAULTS = {
    "trust_stall_days": 5, "trust_stall_points": 25,
    "trust_window_days": 21, "trust_material_ratio": 1.3, "trust_material_points": 25,
    "trust_ot_hours": 12, "trust_ot_count": 4, "trust_ot_window_days": 14, "trust_ot_points": 20,
    "trust_stale_hours": 48, "trust_stale_points": 20,
}


def _flag(rule, title, found, numbers, points, verify):
    return {"rule": rule, "title": title, "found": found, "numbers": numbers,
            "points": int(points), "verify": verify}


def _history(data, site_id):
    return sorted((p for p in data["progress"] if p["site_id"] == site_id),
                  key=lambda p: (p["date"], p["id"]))


def check_stall(data, site, rules):
    """Attendance keeps coming in while the progress figure stays the same."""
    history = _history(data, site["id"])
    if not history:
        return None
    current, since = history[-1]["percent"], history[-1]["date"]
    for row in reversed(history):
        if row["percent"] != current:
            break
        since = row["date"]
    today = parse(rules["today"])
    days = (today - parse(since)).days
    entries = [a for a in data["attendance"]
               if a["site_id"] == site["id"] and since < a["date"] <= rules["today"]]
    if current >= 100 or days < rules["trust_stall_days"] or not entries:
        return None
    return _flag("stall", "Attendance without progress change",
                 f"Progress has stayed at {current:g}% for {days} days while attendance was marked.",
                 f"{len(entries)} attendance entries since {parse(since):%d %b %Y}; limit is {rules['trust_stall_days']:g} days.",
                 rules["trust_stall_points"],
                 "Visit or call the site, check the work done and update the progress figure.")


def check_materials(data, site, rules):
    """Compare material bought in the window with the estimate for the progress gained."""
    rate = site.get("material_rate") or {}
    history = _history(data, site["id"])
    if not rate or not history:
        return None
    start = (parse(rules["today"]) - timedelta(days=int(rules["trust_window_days"]))).isoformat()
    older = [p for p in history if p["date"] <= start]
    base = older[-1] if older else history[0]
    gained = max(history[-1]["percent"] - base["percent"], 0)
    prices = {m["item"]: m["price"] for m in data["materials"]}
    used = sum(e["qty"] * prices.get(e["item"], 0) for e in data["expenses"]
               if e["site_id"] == site["id"] and e["item"] in rate and e["date"] > start)
    expected = sum(qty * gained * prices.get(item, 0) for item, qty in rate.items())
    if not used or (expected and used <= expected * rules["trust_material_ratio"]):
        return None
    compared = f"{used / expected:.2f} times the estimate" if expected else "with no progress gained"
    return _flag("material", "Material use higher than expected",
                 f"Material use in the last {rules['trust_window_days']:g} days is {compared}.",
                 f"Used about {money(used)}; expected about {money(expected)} for {gained:.1f}% "
                 f"progress (today's prices). Limit is {rules['trust_material_ratio']:g} times.",
                 rules["trust_material_points"],
                 "Check the stock at site, delivery notes and whether material was bought in advance.")


def check_overtime(data, site, rules):
    """The same worker logging very long days again and again."""
    start = (parse(rules["today"]) - timedelta(days=int(rules["trust_ot_window_days"]))).isoformat()
    long_days = {}
    for a in data["attendance"]:
        if a["site_id"] == site["id"] and a["date"] > start and a["hours"] >= rules["trust_ot_hours"]:
            long_days.setdefault(a["worker_id"], []).append(a["hours"])
    names = {w["id"]: w["name"] for w in data["workers"]}
    repeat = [f"{names.get(i, 'Unknown')}: {len(h)} days, up to {max(h):g} hours"
              for i, h in long_days.items() if len(h) >= rules["trust_ot_count"]]
    if not repeat:
        return None
    return _flag("overtime", "Repeated very high overtime",
                 f"{len(repeat)} worker(s) often worked {rules['trust_ot_hours']:g} hours or more.",
                 "; ".join(repeat) + f" (last {rules['trust_ot_window_days']:g} days).",
                 rules["trust_ot_points"],
                 "Confirm the hours with the supervisor and check that the workers are getting rest.")


def check_stale(data, site, rules, now=None):
    """The site record has not been touched for too long."""
    try:
        updated = datetime.fromisoformat(site["updated_at"])
    except (TypeError, ValueError):
        return None
    hours = ((now or datetime.now()) - updated).total_seconds() / 3600
    if hours <= rules["trust_stale_hours"]:
        return None
    return _flag("stale", "Site data not updated recently",
                 f"No update for {hours / 24:.0f} days.",
                 f"Last update {updated:%d %b %Y %H:%M} by {site['updated_by']}; "
                 f"limit is {rules['trust_stale_hours']:g} hours.",
                 rules["trust_stale_points"],
                 "Ask the supervisor to send today's attendance, material and progress.")


def trust_report(data, now=None):
    """Score every site, lowest first."""
    rules = {**DEFAULTS, **data["settings"]}
    report = []
    for site in data["sites"]:
        checks = (check_stall(data, site, rules), check_materials(data, site, rules),
                  check_overtime(data, site, rules), check_stale(data, site, rules, now))
        flags = [f for f in checks if f]
        score = max(100 - sum(f["points"] for f in flags), 0)
        label = "No concerns" if not flags else ("Check soon" if score >= 70 else "Needs verification")
        level = "green" if not flags else ("amber" if score >= 70 else "red")
        report.append({"id": site["id"], "name": site["name"], "score": score,
                       "label": label, "level": level, "flags": flags})
    return sorted(report, key=lambda r: (r["score"], r["name"]))

"""Explainable worker ranking and the ripple (what-if) preview for moves."""
import copy
from datetime import timedelta

from .engine import company_metrics, covers, crew_on, parse, skill_coverage


class RuleError(ValueError):
    """A request that breaks a business rule. The message is shown to the user."""


def allocation_on(data, worker_id, day):
    return next((a for a in data["allocations"]
                 if a["worker_id"] == worker_id and covers(a, day)), None)


def suggest(data, site_id, skill, on_date):
    """Rank workers for a role. Score = skill + availability + distance - source impact."""
    day = parse(on_date)
    weights = data["settings"]["score_weights"]
    sites = {s["id"]: s for s in data["sites"]}
    if site_id not in sites:
        raise RuleError("Unknown site.")
    ranked = []
    for worker in data["workers"]:
        if worker["status"] != "active" or skill not in worker["skills"]:
            continue
        current = allocation_on(data, worker["id"], day)
        if current and current["site_id"] == site_id:
            continue
        reasons, impact = [f"Has the {skill} skill"], 0
        if not current:
            availability = weights["free"]
            ended = [a for a in data["allocations"] if a["worker_id"] == worker["id"]
                     and a["to_date"] and a["to_date"] < on_date]
            if ended:
                last = max(ended, key=lambda a: a["to_date"])
                reasons.append(f"Finishes at {sites[last['site_id']]['name']} on {last['to_date']}")
            else:
                reasons.append(f"Unassigned, free on {on_date}")
        else:
            source = sites[current["site_id"]]
            crew = crew_on(data, source["id"], day)
            required = source["required_skills"]
            before = sum(skill_coverage(crew, required).values())
            after = sum(skill_coverage([w for w in crew if w["id"] != worker["id"]], required).values())
            availability = 0
            if after < before:
                impact = weights["gap_penalty"]
                reasons.append(f"Busy at {source['name']}: moving creates a skill gap there")
            else:
                reasons.append(f"Busy at {source['name']}, which has cover for this worker")
        km = worker["home_km"].get(str(site_id), 30)
        distance = max(weights["distance"] - km * weights["distance"] / 40, 0)
        reasons.append(f"{km} km from site")
        score = weights["skill"] + availability + distance - impact
        ranked.append({"id": worker["id"], "name": worker["name"], "skills": worker["skills"],
                       "daily_rate": worker["daily_rate"], "km": km, "free": not current,
                       "from_site": sites[current["site_id"]]["name"] if current else None,
                       "score": round(score), "reasons": reasons})
    return sorted(ranked, key=lambda r: (-r["score"], r["daily_rate"], r["name"]))


def apply_move(data, worker_ids, site_id, on_date):
    """Return a changed copy of the data; the original is never modified."""
    day = parse(on_date)
    if day <= parse(data["settings"]["today"]):
        raise RuleError("The move date must be after today, so recorded attendance stays valid.")
    if not worker_ids:
        raise RuleError("Select at least one worker.")
    if site_id not in {s["id"] for s in data["sites"]}:
        raise RuleError("Unknown site.")
    workers = {w["id"]: w for w in data["workers"]}
    changed = copy.deepcopy(data)
    day_before = (day - timedelta(days=1)).isoformat()
    for worker_id in set(worker_ids):
        if worker_id not in workers or workers[worker_id]["status"] != "active":
            raise RuleError("A selected worker is no longer active.")
        current = allocation_on(changed, worker_id, day)
        if current and current["site_id"] == site_id:
            raise RuleError(f"{workers[worker_id]['name']} is already at that site.")
        kept = []
        for a in changed["allocations"]:
            if a["worker_id"] != worker_id or (a["to_date"] and a["to_date"] < on_date):
                kept.append(a)  # other people and past history stay as they are
            elif a["from_date"] < on_date:
                kept.append({**a, "to_date": day_before})
        kept.append({"id": None, "worker_id": worker_id, "site_id": site_id,
                     "from_date": on_date, "to_date": None})
        changed["allocations"] = kept
    return changed


def ripple(before, after, on_date):
    """Compare two versions of the data and list only what changed."""
    day = parse(on_date)
    old, new = company_metrics(before, day), company_metrics(after, day)
    fields = ("crew", "daily_wage_bill", "finish", "slip_days", "forecast_cost",
              "forecast_margin", "health")
    changes = []
    for a, b in zip(old["sites"], new["sites"]):
        diff = {f: [a[f], b[f]] for f in fields if a[f] != b[f]}
        if diff or a["skills"] != b["skills"]:
            changes.append({"id": a["id"], "name": a["name"], "changes": diff,
                            "skills_before": a["skills"], "skills_after": b["skills"]})
    return {"sites": changes,
            "company": {f: [old["totals"][f], new["totals"][f]]
                        for f in ("forecast_cost", "forecast_margin", "free")}}

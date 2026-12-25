"""Calculation engine. Pure functions only: data in, numbers out, no database access."""
import re
from datetime import date, timedelta

MAX_FORECAST_DAYS = 1500


def parse(value):
    return date.fromisoformat(value)


def money(value):
    """Rupees with Indian digit grouping, for example Rs 12,34,567."""
    digits = str(abs(int(round(value))))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = re.sub(r"\B(?=(\d{2})+(?!\d))", ",", head)
        digits = f"{head},{tail}"
    return ("-" if value < 0 else "") + "₹" + digits


def wage_for(rate, hours, rules):
    """Regular pay is pro-rata up to a standard day; extra hours earn overtime."""
    standard = rules["standard_hours"]
    regular = rate * min(hours, standard) / standard
    overtime = max(hours - standard, 0) * (rate / standard) * rules["overtime_multiplier"]
    return round(regular + overtime, 2)


def is_working_day(day, rules):
    return day.weekday() not in rules["weekly_off"]


def next_working_day(day, rules):
    day += timedelta(days=1)
    for _ in range(14):
        if is_working_day(day, rules):
            break
        day += timedelta(days=1)
    return day


def working_days_between(start, end, rules):
    """Count working days in the inclusive range start..end."""
    total = max((end - start).days + 1, 0)
    return sum(is_working_day(start + timedelta(days=i), rules) for i in range(total))


def planning_date(rules):
    """The coming Monday: the date used for crew counts and new moves."""
    today = parse(rules["today"])
    return today + timedelta(days=7 - today.weekday())


def covers(allocation, day):
    """True when the allocation includes the given date."""
    iso = day.isoformat()
    return allocation["from_date"] <= iso and (not allocation["to_date"] or iso <= allocation["to_date"])


def crew_on(data, site_id, day):
    """Active workers allocated to a site on a date."""
    workers = {w["id"]: w for w in data["workers"] if w["status"] == "active"}
    return [workers[a["worker_id"]] for a in data["allocations"]
            if a["site_id"] == site_id and a["worker_id"] in workers and covers(a, day)]


def skill_coverage(crew, required):
    """Match workers to required slots, one slot per worker, rarest skills first."""
    unused = list(crew)
    filled = {}
    supply = {s: sum(s in w["skills"] for w in crew) for s in required}
    for skill in sorted(required, key=lambda s: (supply[s], s)):
        # Prefer single-skill workers so multi-skilled ones stay free for other slots.
        matches = sorted((w for w in unused if skill in w["skills"]), key=lambda w: len(w["skills"]))
        chosen = matches[:required[skill]]
        for worker in chosen:
            unused.remove(worker)
        filled[skill] = len(chosen)
    return filled


def effective_crew(crew, required, rules):
    """Workers filling a required skill count fully; surplus workers count partially."""
    matched = sum(skill_coverage(crew, required).values())
    return matched + rules["surplus_productivity"] * (len(crew) - matched)


def latest_progress(data, site_id):
    rows = [p for p in data["progress"] if p["site_id"] == site_id]
    return max(rows, key=lambda p: (p["date"], p["id"])) if rows else None


def actual_cost(data, site_id):
    """Money spent in the recorded period: wages from attendance plus material expenses."""
    wages = sum(a["wage"] for a in data["attendance"] if a["site_id"] == site_id)
    materials = sum(e["amount"] for e in data["expenses"] if e["site_id"] == site_id)
    return round(wages, 2), round(materials, 2)


def remaining_materials(data, site):
    """Planned quantity not yet bought, valued at today's supplier price."""
    prices = {m["item"]: m["price"] for m in data["materials"]}
    bought = {}
    for e in data["expenses"]:
        if e["site_id"] == site["id"]:
            bought[e["item"]] = bought.get(e["item"], 0) + e["qty"]
    return round(sum(max(qty - bought.get(item, 0), 0) * prices.get(item, 0)
                     for item, qty in site["material_plan"].items()), 2)


def forecast(data, site, progress_pct):
    """Walk forward one working day at a time until the remaining work is done."""
    rules = data["settings"]
    today = parse(rules["today"])
    remaining = max(100 - progress_pct, 0) / 100 * site["total_worker_days"]
    workers = {w["id"]: w for w in data["workers"] if w["status"] == "active"}
    allocations = [a for a in data["allocations"]
                   if a["site_id"] == site["id"] and a["worker_id"] in workers]
    day, delay_left, labour, days_used, cache = today, site["delay_days"], 0.0, 0, {}
    if remaining <= 0:
        return {"finish": today.isoformat(), "labour": 0, "overhead": 0, "working_days": 0}
    for _ in range(MAX_FORECAST_DAYS):
        day += timedelta(days=1)
        if not is_working_day(day, rules):
            continue
        days_used += 1
        if delay_left > 0:  # site is stopped: overhead accrues but no work happens
            delay_left -= 1
            continue
        key = tuple(a["worker_id"] for a in allocations if covers(a, day))
        if key not in cache:
            crew = [workers[i] for i in key]
            cache[key] = (effective_crew(crew, site["required_skills"], rules),
                          sum(w["daily_rate"] for w in crew))
        output, wage_bill = cache[key]
        share = min(remaining / output, 1) if output else 0
        labour += wage_bill * share
        remaining -= output
        if remaining <= 1e-9:
            return {"finish": day.isoformat(), "labour": round(labour),
                    "overhead": round(days_used * site["daily_overhead"]), "working_days": days_used}
    return {"finish": None, "labour": round(labour),
            "overhead": round(days_used * site["daily_overhead"]), "working_days": None}


def health_of(cpi, slip_days, rules):
    """Green, amber or red from cost performance and schedule slip."""
    if cpi < rules["cpi_red"] or slip_days is None or slip_days > rules["slip_red_days"]:
        return "red"
    if cpi < rules["cpi_green"] or slip_days > 0:
        return "amber"
    return "green"


def site_metrics(data, site, as_of=None):
    """All numbers shown for one site, including the inputs behind them."""
    rules = data["settings"]
    today = parse(rules["today"])
    row = latest_progress(data, site["id"])
    pct = row["percent"] if row else 0
    wages, materials = actual_cost(data, site["id"])
    spent = site["opening_spent"] + wages + materials
    earned = pct / 100 * site["budget"]
    cpi = earned / spent if spent else 1.0
    start, deadline = parse(site["start_date"]), parse(site["deadline"])
    planned = min(max((today - start).days / max((deadline - start).days, 1), 0), 1) * 100
    plan = forecast(data, site, pct)
    material_left = remaining_materials(data, site)
    finish = plan["finish"]
    if finish is None:
        slip = None
    else:
        end = parse(finish)
        slip = (working_days_between(deadline + timedelta(days=1), end, rules) if end > deadline
                else -working_days_between(end + timedelta(days=1), deadline, rules))
    estimate = spent + plan["labour"] + material_left + plan["overhead"]
    crew = crew_on(data, site["id"], as_of or planning_date(rules))
    filled = skill_coverage(crew, site["required_skills"])
    return {
        "id": site["id"], "name": site["name"], "location": site["location"],
        "budget": site["budget"], "progress": pct, "planned_progress": round(planned, 1),
        "wages": wages, "materials": materials, "opening_spent": site["opening_spent"], "spent": round(spent, 2),
        "earned_value": round(earned, 2), "cpi": round(cpi, 3),
        "deadline": site["deadline"], "finish": finish, "slip_days": slip,
        "labour_left": plan["labour"], "material_left": material_left,
        "overhead_left": plan["overhead"], "forecast_cost": round(estimate),
        "forecast_margin": round(site["budget"] - estimate),
        "crew": len(crew), "daily_wage_bill": sum(w["daily_rate"] for w in crew),
        "skills": [{"skill": s, "need": n, "have": filled.get(s, 0)}
                   for s, n in site["required_skills"].items()],
        "health": health_of(cpi, slip, rules), "delay_days": site["delay_days"],
        "updated_at": site["updated_at"], "updated_by": site["updated_by"],
    }


def company_metrics(data, as_of=None):
    day = as_of or planning_date(data["settings"])
    sites = [site_metrics(data, s, day) for s in data["sites"]]
    busy = {a["worker_id"] for a in data["allocations"] if covers(a, day)}
    active = [w for w in data["workers"] if w["status"] == "active"]
    budget = sum(s["budget"] for s in sites)
    spent = sum(s["spent"] for s in sites)
    return {
        "sites": sites,
        "totals": {
            "budget": budget, "spent": round(spent), "remaining": round(budget - spent),
            "forecast_cost": sum(s["forecast_cost"] for s in sites),
            "forecast_margin": sum(s["forecast_margin"] for s in sites),
            "workers": len(active), "free": sum(w["id"] not in busy for w in active),
        },
    }

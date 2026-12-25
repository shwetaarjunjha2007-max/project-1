"""All writes to the database. Each one is validated, versioned and logged."""
import json

from . import db
from .allocation import RuleError, apply_move
from .engine import covers, parse, wage_for


def _number(value, label, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise RuleError(f"{label} must be a number.") from None
    if not low <= number <= high:
        raise RuleError(f"{label} must be between {low:g} and {high:g}.")
    return number


def _find(rows, key, value, label):
    match = next((r for r in rows if r[key] == value), None)
    if not match:
        raise RuleError(f"Unknown {label}.")
    return match


def _text(value, label):
    cleaned = str(value or "").strip()
    if not cleaned or len(cleaned) > 80:
        raise RuleError(f"{label} is required (up to 80 characters).")
    return cleaned


def _touch(conn, site_id, who):
    conn.execute("UPDATE sites SET updated_at=?, updated_by=? WHERE id=?",
                 (db.now_iso(), who, site_id))


def confirm_move(conn, who, body):
    """Apply a previewed move, refusing if the data changed since the preview."""
    data = db.snapshot(conn)
    if body.get("version") != data["settings"]["version"]:
        raise RuleError("Data changed since your preview. Please preview again.")
    ids, site_id, on_date = body["worker_ids"], body["site_id"], body["date"]
    changed = apply_move(data, ids, site_id, on_date)
    moved = set(ids)
    conn.executemany("DELETE FROM allocations WHERE worker_id=?", [(i,) for i in moved])
    conn.executemany(
        "INSERT INTO allocations (worker_id,site_id,from_date,to_date) VALUES (?,?,?,?)",
        [(a["worker_id"], a["site_id"], a["from_date"], a["to_date"])
         for a in changed["allocations"] if a["worker_id"] in moved])
    names = [w["name"] for w in data["workers"] if w["id"] in moved]
    sources = {a["site_id"] for a in data["allocations"]
               if a["worker_id"] in moved and covers(a, parse(on_date))}
    for affected in sources | {site_id}:
        _touch(conn, affected, who)
    target = _find(data["sites"], "id", site_id, "site")
    db.log(conn, who, "Workers moved",
           f"{', '.join(names)} to {target['name']} from {on_date}", site_id)


def add_attendance(conn, who, body):
    data = db.snapshot(conn)
    worker = _find(data["workers"], "id", body.get("worker_id"), "worker")
    day = parse(body["date"])
    if day > parse(data["settings"]["today"]):
        raise RuleError("Attendance cannot be recorded for a future date.")
    site_id = body.get("site_id")
    if not any(a["worker_id"] == worker["id"] and a["site_id"] == site_id and covers(a, day)
               for a in data["allocations"]):
        raise RuleError(f"{worker['name']} is not allocated to this site on {body['date']}.")
    hours = _number(body.get("hours"), "Hours", 0.5, 16)
    wage = wage_for(worker["daily_rate"], hours, data["settings"])
    conn.execute(
        "INSERT INTO attendance (worker_id,site_id,date,hours,wage,updated_at,updated_by) "
        "VALUES (?,?,?,?,?,?,?) ON CONFLICT(worker_id,date) DO UPDATE SET hours=excluded.hours, "
        "wage=excluded.wage, site_id=excluded.site_id, updated_at=excluded.updated_at, "
        "updated_by=excluded.updated_by",
        (worker["id"], site_id, body["date"], hours, wage, db.now_iso(), who))
    _touch(conn, site_id, who)
    db.log(conn, who, "Attendance", f"{worker['name']}: {hours:g} h on {body['date']}", site_id)


def add_expense(conn, who, body):
    data = db.snapshot(conn)
    site = _find(data["sites"], "id", body.get("site_id"), "site")
    material = _find(data["materials"], "item", body.get("item"), "material")
    qty = _number(body.get("qty"), "Quantity", 0.1, 1_000_000)
    conn.execute(
        "INSERT INTO expenses (site_id,item,qty,unit_price,amount,date,updated_at,updated_by) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (site["id"], material["item"], qty, material["price"], round(qty * material["price"], 2),
         data["settings"]["today"], db.now_iso(), who))
    _touch(conn, site["id"], who)
    db.log(conn, who, "Material used",
           f"{qty:g} {material['unit']} {material['item']} at {site['name']}", site["id"])


def add_progress(conn, who, body):
    data = db.snapshot(conn)
    site = _find(data["sites"], "id", body.get("site_id"), "site")
    pct = _number(body.get("percent"), "Progress", 0, 100)
    conn.execute("INSERT INTO progress (site_id,date,percent,updated_at,updated_by) VALUES (?,?,?,?,?)",
                 (site["id"], data["settings"]["today"], pct, db.now_iso(), who))
    _touch(conn, site["id"], who)
    db.log(conn, who, "Progress updated", f"{site['name']}: {pct:g}%", site["id"])


def site_delay(conn, who, body):
    site = _find(db.snapshot(conn)["sites"], "id", body.get("site_id"), "site")
    days = int(_number(body.get("days"), "Delay days", 0, 365))
    conn.execute("UPDATE sites SET delay_days=? WHERE id=?", (days, site["id"]))
    _touch(conn, site["id"], who)
    db.log(conn, who, "Site delay", f"{site['name']} stopped for {days} working days", site["id"])


def price_change(conn, who, body):
    material = _find(db.snapshot(conn)["materials"], "item", body.get("item"), "material")
    pct = _number(body.get("percent"), "Price change %", -90, 500)
    price = round(material["price"] * (1 + pct / 100), 2)
    conn.execute("UPDATE materials SET price=? WHERE item=?", (price, material["item"]))
    db.log(conn, who, "Supplier price change",
           f"{material['item']} {pct:+g}%: {material['price']:g} to {price:g} per {material['unit']}")


def worker_status(conn, who, body):
    worker = _find(db.snapshot(conn)["workers"], "id", body.get("worker_id"), "worker")
    status = body.get("status")
    if status not in ("active", "left"):
        raise RuleError("Status must be active or left.")
    conn.execute("UPDATE workers SET status=?, updated_at=?, updated_by=? WHERE id=?",
                 (status, db.now_iso(), who, worker["id"]))
    db.log(conn, who, "Worker status", f"{worker['name']} marked {status}")


def add_worker(conn, who, body):
    name = _text(body.get("name"), "Name")
    skills = [s.strip().title() for s in str(body.get("skills", "")).split(",") if s.strip()]
    if not skills:
        raise RuleError("Enter at least one skill.")
    rate = _number(body.get("daily_rate"), "Daily rate", 1, 100_000)
    sites = db.snapshot(conn)["sites"]
    distance = {str(s["id"]): 15 for s in sites}
    conn.execute("INSERT INTO workers (name,skills,daily_rate,home_km,updated_at,updated_by) "
                 "VALUES (?,?,?,?,?,?)", (name, json.dumps(skills), rate, json.dumps(distance),
                                          db.now_iso(), who))
    db.log(conn, who, "Worker added", f"{name} ({', '.join(skills)})")


def add_site(conn, who, body):
    data = db.snapshot(conn)
    name = _text(body.get("name"), "Site name")
    budget = _number(body.get("budget"), "Budget", 1, 10**10)
    work = _number(body.get("total_worker_days"), "Total worker-days", 1, 10**7)
    deadline = parse(str(body.get("deadline", ""))).isoformat()
    if deadline <= data["settings"]["today"]:
        raise RuleError("Deadline must be in the future.")
    required = {}
    for part in str(body.get("required_skills", "")).split(","):
        skill, _, count = part.partition(":")
        if skill.strip():
            required[skill.strip().title()] = int(_number(count, f"Count for {skill.strip()}", 1, 1000))
    if not required:
        raise RuleError("Enter required skills like Mason:4, Electrician:2.")
    cursor = conn.execute(
        "INSERT INTO sites (name,location,budget,start_date,deadline,total_worker_days,"
        "daily_overhead,required_skills,material_plan,updated_at,updated_by) "
        "VALUES (?,?,?,?,?,?,2500,?,'{}',?,?)",
        (name, str(body.get("location", ""))[:80], budget, data["settings"]["today"], deadline,
         work, json.dumps(required), db.now_iso(), who))
    db.log(conn, who, "Site added", name, cursor.lastrowid)


EDITABLE_RULES = {
    "standard_hours": (1, 16), "overtime_multiplier": (1, 5), "surplus_productivity": (0, 1),
    "cpi_green": (0, 2), "cpi_red": (0, 2), "slip_red_days": (0, 365), "stale_hours": (1, 8760),
}


def update_rules(conn, who, body):
    """Change business rules without touching code. Recorded wages are not rewritten."""
    current = db.get_settings(conn)
    changes = []
    for key, (low, high) in EDITABLE_RULES.items():
        if key in body:
            value = _number(body[key], key.replace("_", " "), low, high)
            if value != current[key]:
                db.set_setting(conn, key, value)
                changes.append(f"{key} = {value:g}")
                current[key] = value
    if current["cpi_red"] > current["cpi_green"]:
        raise RuleError("The red CPI limit cannot be higher than the green limit.")
    if changes:
        db.log(conn, who, "Rules changed", ", ".join(changes))


TRUST_LIMITS = {
    "trust_stall_days": (1, 60), "trust_stall_points": (0, 100), "trust_window_days": (7, 90),
    "trust_material_ratio": (1, 10), "trust_material_points": (0, 100), "trust_ot_hours": (9, 16),
    "trust_ot_count": (1, 60), "trust_ot_window_days": (1, 90), "trust_ot_points": (0, 100),
    "trust_stale_hours": (1, 8760), "trust_stale_points": (0, 100),
}


def update_trust_rules(conn, who, body):
    """Settings page: thresholds and points used by the Site Truth Check."""
    current = db.get_settings(conn)
    changes = []
    for key, (low, high) in TRUST_LIMITS.items():
        if key in body:
            value = _number(body[key], key.replace("trust_", "").replace("_", " "), low, high)
            if value != current.get(key):
                db.set_setting(conn, key, value)
                changes.append(f"{key.replace('trust_', '')} = {value:g}")
    if changes:
        db.log(conn, who, "Trust settings changed", ", ".join(changes))


ACTIONS = {
    "move": confirm_move, "attendance": add_attendance, "expense": add_expense,
    "progress": add_progress, "delay": site_delay, "price": price_change,
    "worker-status": worker_status, "worker": add_worker, "site": add_site,
    "rules": update_rules, "trust-rules": update_trust_rules,
}

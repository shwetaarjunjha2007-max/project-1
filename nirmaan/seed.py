"""Repeatable demo data: 5 sites, 100 workers and a month of records (fictional)."""
import json
import random
from datetime import date, timedelta

from . import db
from .engine import wage_for
from .trust import DEFAULTS as TRUST_DEFAULTS

TODAY = date(2026, 12, 24)
RULES = {
    "today": TODAY.isoformat(), "version": 1,
    "standard_hours": 9, "overtime_multiplier": 1.5, "weekly_off": [6],
    "surplus_productivity": 0.4, "cpi_green": 0.95, "cpi_red": 0.75, "slip_red_days": 10,
    "stale_hours": 24,
    "score_weights": {"skill": 40, "free": 35, "distance": 25, "gap_penalty": 20},
}
MATERIALS = [("Cement", "bag", 390), ("Steel", "kg", 68), ("Sand", "cu ft", 55),
             ("Bricks", "pcs", 9), ("Cable", "m", 42)]
# name, location, start offset, deadline offset, progress %, target CPI, days ahead of deadline
SITES = [
    ("Site A - Riverside Towers", "North Zone", -60, 90, 38, 1.04, 4),
    ("Site B - Metro Plaza", "East Zone", -90, 60, 45, 0.82, 1),
    ("Site C - Green Valley School", "South Zone", -75, 75, 52, 0.98, 3),
    ("Site D - City Hospital Wing", "West Zone", -120, 45, 71, 0.91, -2),
    ("Site E - Lakeview Villas", "Central Zone", -40, 110, 24, 1.01, 6),
]
# skills present at each site today
CREWS = [
    {"Mason": 8, "Carpenter": 4, "Helper": 6},
    {"Electrician": 8, "Mason": 6, "Plumber": 3, "Helper": 5},
    {"Mason": 7, "Painter": 3, "Carpenter": 3, "Helper": 4},
    {"Electrician": 4, "Plumber": 5, "Welder": 3, "Helper": 4},
    {"Mason": 5, "Carpenter": 3, "Helper": 4},
]
REQUIRED = [
    {"Mason": 8, "Carpenter": 4, "Electrician": 6},
    {"Electrician": 5, "Mason": 6, "Plumber": 3},
    {"Mason": 7, "Painter": 3, "Carpenter": 3},
    {"Electrician": 4, "Plumber": 5, "Welder": 4},
    {"Mason": 5, "Carpenter": 3, "Plumber": 2},
]
FREE = {"Electrician": 3, "Plumber": 2, "Welder": 1, "Mason": 2, "Painter": 2, "Helper": 2,
        "Carpenter": 1}
RATES = {"Mason": 900, "Electrician": 1000, "Carpenter": 850, "Plumber": 950, "Painter": 750,
         "Welder": 1050, "Helper": 600}
FIRST = ["Aarav", "Vivek", "Ravi", "Suresh", "Imran", "Deepak", "Manoj", "Sanjay", "Anil",
         "Farhan", "Kiran", "Ganesh", "Rahul", "Ajay", "Nitin", "Pooja", "Sunita", "Meena"]
LAST = ["Sharma", "Patil", "Yadav", "Shaikh", "Kumar", "Verma", "Jadhav", "Singh", "Das",
        "Nair", "Gupta", "Pawar"]


def seed(conn):
    """Fill an empty database. The fixed random seed makes every run identical."""
    rng = random.Random(2026)
    stamp = db.now_iso()
    for key, value in RULES.items():
        db.set_setting(conn, key, value)
    conn.executemany("INSERT INTO materials VALUES (?,?,?)", MATERIALS)
    long_day_workers = []  # two Site D workers get repeated long days for the demo
    groups = [(skill, site) for site, crew in enumerate(CREWS, 1)
              for skill, count in crew.items() for _ in range(count)]
    groups += [(skill, None) for skill, count in FREE.items() for _ in range(count)]
    # Top up to 100 workers with unassigned general helpers.
    groups += [("Helper", None)] * (100 - len(groups))
    names = rng.sample([f"{f} {l}" for f in FIRST for l in LAST], len(groups))
    days = [TODAY - timedelta(days=i) for i in range(30, -1, -1)]
    days = [d for d in days if d.weekday() not in RULES["weekly_off"]]
    finishing = 0
    for worker_id, ((skill, site), name) in enumerate(zip(groups, names), 1):
        rate = RATES[skill] + rng.choice([-50, 0, 0, 50])
        distance = {str(s): rng.randint(2, 35) for s in range(1, 6)}
        conn.execute("INSERT INTO workers VALUES (?,?,?,?,?,'active',?,?)",
                     (worker_id, name, json.dumps([skill]), rate, json.dumps(distance), stamp, "system"))
        if site is None:
            continue
        end = None
        if site == 2 and skill == "Electrician" and finishing < 3:
            end, finishing = TODAY.isoformat(), finishing + 1  # demo: 3 finish this week
        conn.execute("INSERT INTO allocations (worker_id,site_id,from_date,to_date) VALUES (?,?,?,?)",
                     (worker_id, site, days[0].isoformat(), end))
        if site == 4 and len(long_day_workers) < 2:
            long_day_workers.append(worker_id)
        for day in days:
            if rng.random() < 0.08:
                continue
            hours = rng.choice([9, 9, 9, 9, 10, 8])
            if worker_id in long_day_workers and day > TODAY - timedelta(days=9):
                hours = 13
            conn.execute("INSERT INTO attendance (worker_id,site_id,date,hours,wage,updated_at,"
                         "updated_by) VALUES (?,?,?,?,?,?,?)",
                         (worker_id, site, day.isoformat(), hours, wage_for(rate, hours, RULES),
                          stamp, "system"))
    for site_id, spec in enumerate(SITES, 1):
        _seed_site(conn, rng, site_id, spec, days, stamp)
    db.log(conn, "system", "Demo data created", "5 sites, 100 workers, one month of records")


def _seed_site(conn, rng, site_id, spec, days, stamp):
    """Create one site, then size its budget and workload to match the demo story."""
    name, location, start, deadline, pct, cpi, lead = spec
    for day in days[::4]:
        for item, _, price in rng.sample(MATERIALS, 3):
            qty = {"Cement": 45, "Steel": 260, "Sand": 220, "Bricks": 1400, "Cable": 220}[item]
            qty = round(qty * rng.uniform(0.6, 1.4))
            conn.execute("INSERT INTO expenses (site_id,item,qty,unit_price,amount,date,updated_at,"
                         "updated_by) VALUES (?,?,?,?,?,?,?,?)",
                         (site_id, item, qty, price, qty * price, day.isoformat(), stamp, "system"))
    bought = dict(conn.execute("SELECT item, SUM(qty) FROM expenses WHERE site_id=? GROUP BY item",
                               (site_id,)).fetchall())
    plan = {item: round(qty * (1 + (100 - pct) / pct * 0.5)) for item, qty in bought.items()}
    required = REQUIRED[site_id - 1]
    conn.execute(
        "INSERT INTO sites (id,name,location,budget,start_date,deadline,total_worker_days,"
        "daily_overhead,required_skills,material_plan,updated_at,updated_by) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (site_id, name, location, 1, (TODAY + timedelta(days=start)).isoformat(),
         (TODAY + timedelta(days=deadline)).isoformat(), 1, 2500, json.dumps(required),
         json.dumps(plan), stamp, "system"))
    shares = (0.8, 0.87, 0.93, 1)
    if site_id == 3:  # demo: no progress change for a week although work is recorded
        shares = (0.86, 0.93, 1, 1)
    for offset, share in zip((21, 14, 7, 0), shares):
        updated = stamp
        if site_id == 5:  # one site is deliberately out of date to show the stale badge
            updated = "2026-01-01T09:00:00"
        conn.execute("INSERT INTO progress (site_id,date,percent,updated_at,updated_by) "
                     "VALUES (?,?,?,?,?)", (site_id, (TODAY - timedelta(days=offset)).isoformat(),
                                            round(pct * share, 1), updated, "system"))
    if site_id == 5:
        conn.execute("UPDATE sites SET updated_at='2026-01-01T09:00:00' WHERE id=5")
    _size_workload(conn, site_id, deadline, lead, pct)
    _size_budget(conn, site_id, pct, cpi)
    _set_material_rate(conn, site_id)


def _set_material_rate(conn, site_id):
    """Estimated material per 1% progress. Site D's estimate is set low to show a flag."""
    start = (TODAY - timedelta(days=TRUST_DEFAULTS["trust_window_days"])).isoformat()
    rows = conn.execute("SELECT percent FROM progress WHERE site_id=? ORDER BY date", (site_id,))
    percents = [r[0] for r in rows]
    gained = percents[-1] - percents[0]
    excess = 1.6 if site_id == 4 else 1.0
    used = conn.execute("SELECT item, SUM(qty) FROM expenses WHERE site_id=? AND date>? GROUP BY item",
                        (site_id, start)).fetchall()
    rate = {item: qty / gained / excess for item, qty in used}
    conn.execute("UPDATE sites SET material_rate=? WHERE id=?", (json.dumps(rate), site_id))


def add_trust_support(conn):
    """Upgrade a database made by an earlier version without touching its records."""
    columns = [r[1] for r in conn.execute("PRAGMA table_info(sites)")]
    if "material_rate" not in columns:
        conn.execute("ALTER TABLE sites ADD COLUMN material_rate TEXT NOT NULL DEFAULT '{}'")
    current = db.get_settings(conn)
    for key, value in TRUST_DEFAULTS.items():
        if key not in current:
            db.set_setting(conn, key, value)


def _size_workload(conn, site_id, deadline, lead, pct):
    """Pick total worker-days so the current crew finishes `lead` days before the deadline."""
    from .engine import effective_crew, crew_on, working_days_between, planning_date
    data = db.snapshot(conn)
    site = next(s for s in data["sites"] if s["id"] == site_id)
    crew = crew_on(data, site_id, planning_date(RULES))
    output = effective_crew(crew, site["required_skills"], RULES)
    available = working_days_between(TODAY + timedelta(days=1),
                                     TODAY + timedelta(days=deadline), RULES) - lead
    total = round(output * available / (1 - pct / 100), 1)
    conn.execute("UPDATE sites SET total_worker_days=? WHERE id=?", (total, site_id))


def _size_budget(conn, site_id, pct, cpi):
    """Set budget and earlier spend so cost performance and forecast agree."""
    from .engine import site_metrics
    data = db.snapshot(conn)
    site = next(s for s in data["sites"] if s["id"] == site_id)
    now = site_metrics(data, site)
    remaining = now["forecast_cost"] - now["spent"]
    total = max(remaining * pct / (100 - pct), now["spent"])
    opening = round(total - now["spent"])
    budget = round(cpi * total / (pct / 100), -4)
    conn.execute("UPDATE sites SET opening_spent=?, budget=? WHERE id=?", (opening, budget, site_id))


def init_database(path, reset=False):
    """Create the schema and seed it if empty (or rebuild it when reset is requested)."""
    with db.connect(path) as conn:
        if reset:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            for table in tables:
                conn.execute(f"DROP TABLE {table}")
        conn.executescript(db.SCHEMA)
        add_trust_support(conn)
        if not conn.execute("SELECT 1 FROM sites").fetchone():
            seed(conn)

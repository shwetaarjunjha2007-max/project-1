"""Offline Smart Assistant. Keyword rules over live data; it only reads, never writes."""
import re
from datetime import date

from .allocation import suggest
from .engine import company_metrics, money, planning_date
from .trust import trust_report

EXAMPLES = ["Which site is at risk?", "Why is Site B amber?", "Who can fill the electrician gap?",
            "How much budget is left?", "Why is the trust score low?", "What should I do today?"]
WORDS = {"green": "On track", "amber": "At risk", "red": "Critical"}


def _reply(text, next_step="", link=None):
    return {"text": text, "next": next_step, "link": link}


def _unknown():
    return {"text": "Sorry, I did not understand that. Please try one of these:",
            "next": "", "link": None, "examples": EXAMPLES}


def find_site(question, sites):
    """Match "site b" or part of the site's own name."""
    for site in sites:
        parts = [p.strip().lower() for p in site["name"].split(" - ")]
        if any(len(p) > 3 and re.search(rf"\b{re.escape(p)}\b", question) for p in parts):
            return site
    return None


def schedule(site):
    days = site["slip_days"]
    if days is None:
        return "it will not finish with the current crew"
    unit = "working day" if abs(days) == 1 else "working days"
    if days > 0:
        return f"it is forecast {days} {unit} late"
    return f"it is forecast {-days} {unit} before the deadline"


def nice_date(iso):
    day = date.fromisoformat(iso)
    return f"{day.day} {day:%b %Y}"


def reasons(site, rules):
    found = []
    if site["cpi"] < rules["cpi_green"]:
        found.append(f"CPI is {site['cpi']:.2f} (green needs {rules['cpi_green']:g}): "
                     f"work worth {money(site['earned_value'])} has cost {money(site['spent'])}")
    if site["slip_days"] is None or site["slip_days"] > 0:
        found.append(schedule(site))
    return found


def biggest_gap(sites, skill=None):
    gaps = [(k["need"] - k["have"], s, k["skill"]) for s in sites for k in s["skills"]
            if k["need"] > k["have"] and (skill is None or k["skill"] == skill)]
    return max(gaps, key=lambda g: g[0]) if gaps else None


def answer_risk(ctx):
    rank = {"red": 0, "amber": 1, "green": 2}
    risky = sorted((s for s in ctx["sites"] if s["health"] != "green"),
                   key=lambda s: (rank[s["health"]], s["cpi"]))
    if not risky:
        return _reply("No site is at risk now. All sites are on track.",
                      "Check the trust scores to confirm the data is reliable.", "trust")
    lines = [f"• {s['name']}: {WORDS[s['health']]}, CPI {s['cpi']:.2f}, {schedule(s)}." for s in risky]
    return _reply(f"{len(risky)} site(s) need attention:\n" + "\n".join(lines),
                  f"Open {risky[0]['name']} first and review its costs.", f"site/{risky[0]['id']}")


def answer_why(ctx, site):
    if not site:
        return answer_risk(ctx)
    found = reasons(site, ctx["rules"])
    if not found:
        return _reply(f"{site['name']} is on track. CPI is {site['cpi']:.2f} and {schedule(site)}.",
                      "Keep progress and attendance updated every day.", f"site/{site['id']}")
    step = ("Review material and wage spending against the work done."
            if site["cpi"] < ctx["rules"]["cpi_green"] else "Preview adding free workers to this site.")
    return _reply(f"{site['name']} is {WORDS[site['health']]} ({site['health']}) because:\n• "
                  + "\n• ".join(found) + f".\nForecast cost is {money(site['forecast_cost'])} "
                  f"against a budget of {money(site['budget'])}.", step, f"site/{site['id']}")


def answer_gap(ctx, site, skill):
    pool = [site] if site else ctx["sites"]
    gap = biggest_gap(pool, skill)
    if not gap:
        where = f" at {site['name']}" if site else ""
        return _reply(f"There is no {skill or 'skill'} gap{where} on {nice_date(ctx['date'])}.",
                      "No move is needed now.", "allocate")
    count, target, skill = gap
    ranked = suggest(ctx["data"], target["id"], skill, ctx["date"])
    free = [w for w in ranked if w["free"]][:count]
    text = f"{target['name']} needs {count} more {skill} worker(s) from {nice_date(ctx['date'])}."
    if free:
        text += f"\nBest free workers ({len(free)}):\n" + "\n".join(
            f"• {w['name']}: score {w['score']}, {w['km']} km, {money(w['daily_rate'])} per day"
            for w in free)
    if len(free) < count:
        text += f"\nStill short by {count - len(free)}. Moving a busy worker may hurt another site."
    step = ("Preview the move, check the impact, then confirm it yourself." if free
            else "Preview a transfer, or add a new worker with this skill.")
    return _reply(text, step, f"allocate/{target['id']}:{skill}")


def answer_budget(ctx, site):
    if site:
        left = site["budget"] - site["spent"]
        return _reply(f"{site['name']}: {money(left)} left of {money(site['budget'])}. "
                      f"Spent {money(site['spent'])}. Forecast margin at completion is "
                      f"{money(site['forecast_margin'])}.",
                      "Check remaining material and labour costs on the site page.", f"site/{site['id']}")
    total = ctx["totals"]
    worst = min(ctx["sites"], key=lambda s: s["forecast_margin"]) if ctx["sites"] else None
    text = (f"Company budget left: {money(total['remaining'])} of {money(total['budget'])} "
            f"(spent {money(total['spent'])}).\nForecast cost at completion is "
            f"{money(total['forecast_cost'])}, so the margin is {money(total['forecast_margin'])}.")
    if worst and worst["forecast_margin"] < 0:
        return _reply(text, f"Start with {worst['name']}: forecast {money(-worst['forecast_margin'])} "
                      "over budget.", f"site/{worst['id']}")
    return _reply(text, "Keep checking the forecast after each change.", "dashboard")


def answer_trust(ctx, site):
    report = ctx["trust"]
    row = next((r for r in report if site and r["id"] == site["id"]), report[0] if report else None)
    if not row or not row["flags"]:
        name = row["name"] if row else "Every site"
        return _reply(f"{name} has no trust flags.", "Keep the daily updates coming.", "trust")
    lines = [f"• {f['title']} (-{f['points']}): {f['found']} {f['numbers']}" for f in row["flags"]]
    return _reply(f"{row['name']} has a trust score of {row['score']}/100. This needs verification; "
                  "it is not proof of any wrongdoing.\n" + "\n".join(lines),
                  row["flags"][0]["verify"], "trust")


def answer_today(ctx):
    tasks = []
    for site in ctx["sites"]:
        if site["health"] == "red":
            tasks.append(f"Act on {site['name']}: critical, CPI {site['cpi']:.2f}, {schedule(site)}.")
    for row in ctx["trust"]:
        if row["flags"]:
            tasks.append(f"Verify {row['name']} (trust {row['score']}/100): {row['flags'][0]['title']}.")
    gap = biggest_gap(ctx["sites"])
    if gap:
        tasks.append(f"Fill {gap[0]} {gap[2]} at {gap[1]['name']}.")
    for site in ctx["sites"]:
        if site["health"] == "amber":
            tasks.append(f"Review {site['name']}: at risk, CPI {site['cpi']:.2f}, {schedule(site)}.")
    if not tasks:
        return _reply("Nothing urgent today.", "Record today's attendance and progress.", "field")
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(tasks[:5], 1))
    return _reply("Your priorities for today:\n" + lines, "Start with item 1.",
                  "trust" if tasks[0].startswith("Verify") else "dashboard")


def answer(data, question):
    """Pick a topic from keywords and answer it with freshly calculated numbers."""
    q = re.sub(r"\s+", " ", str(question or "").lower()).strip()[:200]
    company = company_metrics(data)
    ctx = {"data": data, "sites": company["sites"], "totals": company["totals"],
           "rules": data["settings"], "trust": trust_report(data),
           "date": planning_date(data["settings"]).isoformat()}
    site = find_site(q, ctx["sites"])
    skills = {s for w in data["workers"] for s in w["skills"]} | {
        s for row in data["sites"] for s in row["required_skills"]}
    skill = next((s for s in sorted(skills) if re.search(rf"\b{re.escape(s.lower())}s?\b", q)), None)

    def has(*words):
        return any(re.search(rf"\b{w}", q) for w in words)

    if has("trust", "verify", "verification", "flag"):
        return answer_trust(ctx, site)
    if has("gap", "fill", "shortage", "short of") or (skill and has("who", "need", "find")):
        return answer_gap(ctx, site, skill)
    if has("budget", "money", "spent", "spend", "cost", "remaining"):
        return answer_budget(ctx, site)
    if has("today", "priority", "priorities", "what should", "to do"):
        return answer_today(ctx)
    if site and has("why", "amber", "red", "green", "status", "risk", "how is"):
        return answer_why(ctx, site)
    if has("risk", "critical", "amber", "red", "delay", "late"):
        return answer_risk(ctx)
    return _unknown()

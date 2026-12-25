# NirmaanOps

Construction contractor coordination: workers, sites, attendance, materials, budgets and
progress in one connected system. Problem statement PS-03.

## Run

```bash
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000. A phone on the same Wi-Fi can open `http://<laptop-ip>:5000`.
The database is created with demo data on first start.

## Test

```bash
python -m unittest discover -s tests
```

## Structure

| Path | Purpose |
|---|---|
| `app.py` | Web server and JSON API |
| `nirmaan/engine.py` | Wages, cost, forecast and health (pure functions) |
| `nirmaan/allocation.py` | Worker ranking and ripple preview |
| `nirmaan/actions.py` | Validated writes and change log |
| `nirmaan/db.py`, `nirmaan/seed.py` | Storage and fictional demo data |
| `static/`, `templates/` | Interface |
| `tests/` | Automated checks |

## Assumptions

- Wage: daily rate x hours / 9, capped at one day, plus overtime at 1.5x the hourly rate.
- Spend: spend before records began, plus wages, plus materials at the purchase-day price.
- Earned value: progress x budget. CPI: earned value / spend.
- Forecast: one working day at a time, Sunday off. A worker filling a required skill counts
  as 1, a surplus worker as 0.4. Site overhead is Rs 2,500 per working day.
- Health: red if CPI < 0.75 or more than 10 working days late; amber if CPI < 0.95 or late.
- Planned progress assumes work spreads evenly between start and deadline.
- Budgets and earlier spend in the demo data are generated to illustrate different outcomes.

## Limits

- Prototype without login; the role selector only labels the change log.
- Offline entry works while the page is already open. Progress updates need a connection.
- Distances are sample values. Use on a trusted network only.

## Site Truth Check

Each site starts at 100. A rule that triggers deducts points; limits are editable in Settings.

| Rule | Default limit | Points |
|---|---|---|
| Attendance marked, progress unchanged | 5 days | 25 |
| Material bought vs estimate for progress gained | over 1.3 times in 21 days | 25 |
| Same worker on very long days | 12 hours, 4 times in 14 days | 20 |
| Site data not updated | 48 hours | 20 |

A flag means "needs verification". It is not proof of fraud. Material estimates exist only for
the demo sites; a newly added site skips that rule. After upgrading from an older copy, use
"Reset demo data" once to load the sample flags.

## Smart Assistant

Keyword rules in `nirmaan/assistant.py` answer from live data. No API key or internet is needed,
but the app server must be running. It never changes data.

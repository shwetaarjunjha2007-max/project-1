/* Workers list, live scenarios, editable rules, change log and assumptions. */
(() => {
  const { money, esc } = App;
  let search = "";

  // Build a form from [name, label, type, extra] rows and send it to one server action.
  const field = ([name, label, type, extra]) => `<label class="field">${label}${type === "select"
    ? `<select name="${name}">${extra}</select>`
    : `<input name="${name}" type="${type}" ${extra || ""} required>`}</label>`;
  const form = (action, title, fields, button) => `<form class="card" data-action="${action}">
    <h2>${title}</h2><div class="form">${fields.map(field).join("")}<button>${button}</button></div></form>`;

  function bindForms(view) {
    view.querySelectorAll("form[data-action]").forEach((element) => {
      element.onsubmit = async (event) => {
        event.preventDefault();
        const data = Object.fromEntries(new FormData(element));
        ["site_id", "worker_id"].forEach((key) => { if (data[key]) data[key] = Number(data[key]); });
        document.activeElement.blur();
        await App.act(element.dataset.action, data);
      };
    });
  }

  App.views.scenarios = (view) => {
    const { sites, materials, rules } = App.state;
    const siteList = App.options(sites, (s) => s.id, (s) => s.name);
    const number = (name, label) => [name, label, "number", `step="any" value="${rules[name]}"`];
    view.innerHTML = `<h1>Scenarios &amp; rules</h1>
      <p class="muted">Introduce a new situation without changing any code.</p>
      <div class="grid">
        ${form("delay", "Site delay", [["site_id", "Site", "select", siteList],
          ["days", "Stopped working days (0 clears)", "number", 'min="0" value="5"']], "Apply delay")}
        ${form("price", "Supplier price change", [["item", "Material", "select",
          App.options(materials, (m) => m.item, (m) => `${m.item} (₹${m.price})`, "Steel")],
          ["percent", "Change (%)", "number", 'step="any" value="12"']], "Apply price")}
        ${form("site", "New site", [["name", "Name", "text"], ["location", "Location", "text"],
          ["budget", "Budget (₹)", "number", 'min="1"'], ["deadline", "Deadline", "date"],
          ["total_worker_days", "Work (worker-days)", "number", 'min="1"'],
          ["required_skills", "Skills, e.g. Mason:4", "text"]], "Add site")}
        ${form("rules", "Business rules", [number("standard_hours", "Standard hours"),
          number("overtime_multiplier", "Overtime multiplier"), number("surplus_productivity", "Surplus productivity"),
          number("cpi_green", "Green CPI from"), number("cpi_red", "Red CPI below"),
          number("slip_red_days", "Red if late over (days)"), number("stale_hours", "Stale after (hours)")], "Save rules")}
      </div>
      <button id="reset" class="ghost">Reset demo data</button>`;
    bindForms(view);
    view.querySelector("#reset").onclick = async () => {
      if (!window.confirm("Delete all changes and restore the demo data?")) return;
      try { await App.request("/api/reset", {}); await App.refresh(); App.toast("Demo data restored."); }
      catch (error) { App.toast(error.message, true); }
    };
  };

  App.views.workers = (view) => {
    const { workers, sites } = App.state;
    const siteName = new Map(sites.map((s) => [s.id, s.name]));
    view.innerHTML = `<h1>Workers</h1>
      ${form("worker", "Add a worker", [["name", "Name", "text"], ["skills", "Skills (comma separated)", "text"],
        ["daily_rate", "Daily rate (₹)", "number", 'min="1"']], "Add worker")}
      <p><input id="search" type="search" placeholder="Search name, skill or site" aria-label="Search workers" value="${esc(search)}"></p>
      <div class="card" id="list"></div>`;
    const list = () => {
      const rows = workers.filter((w) => `${w.name} ${w.skills.join(" ")} ${siteName.get(w.site_id) || "free"}`
        .toLowerCase().includes(search.toLowerCase()));
      view.querySelector("#list").innerHTML = App.table(
        ["Name", "Skills", "Daily rate", `Site on ${App.date(App.state.plan_date)}`, "Last change", ""],
        rows.map((w) => `<tr><td>${esc(w.name)}</td><td>${esc(w.skills.join(", "))}</td><td>${money(w.daily_rate)}</td>
          <td>${w.status === "left" ? '<span class="pill red">Left</span>' : esc(siteName.get(w.site_id) || "Free")}</td>
          <td>${App.stamp(w)}</td><td><button class="ghost" data-id="${w.id}"
          data-status="${w.status === "left" ? "active" : "left"}">${w.status === "left" ? "Rejoin" : "Mark left"}</button></td></tr>`));
      view.querySelectorAll("[data-status]").forEach((b) => {
        b.onclick = () => App.act("worker-status", { worker_id: Number(b.dataset.id), status: b.dataset.status });
      });
    };
    view.querySelector("#search").oninput = (event) => { search = event.target.value; list(); };
    bindForms(view);
    list();
  };

  App.views.log = (view) => {
    view.innerHTML = `<h1>Change log</h1><p class="muted">Who changed what, and when (latest 100).</p>
      <div class="card">${App.table(["When", "Who", "Action", "Detail"], App.state.log.map((l) =>
        `<tr><td>${esc(l.at.replace("T", " "))}</td><td>${esc(l.who)}</td><td>${esc(l.action)}</td>
        <td>${esc(l.detail)}</td></tr>`))}</div>`;
  };

  App.views.assumptions = (view) => {
    const r = App.state.rules;
    const item = (title, text) => `<div class="card"><h2>${title}</h2><p>${text}</p></div>`;
    view.innerHTML = `<h1>How we calculate</h1><p class="muted">These follow the current rules.</p><div class="grid">
      ${item("Wages", `Regular pay = daily rate × hours ÷ ${r.standard_hours}, capped at one day.
        Overtime after ${r.standard_hours} hours is paid at ${r.overtime_multiplier}× the hourly rate.`)}
      ${item("Spend", "Earlier spend (before records began) + wages from attendance + material purchases at the price on that day.")}
      ${item("Earned value", "Progress % × budget. CPI = earned value ÷ spend. Below 1 means overspending.")}
      ${item("Forecast", `We walk forward one working day at a time. A worker filling a required skill counts as 1;
        a surplus worker counts as ${r.surplus_productivity}. Sunday is off.`)}
      ${item("Allocation score", `Skill ${r.score_weights.skill} + free ${r.score_weights.free}
        + nearness up to ${r.score_weights.distance} − ${r.score_weights.gap_penalty} if the source site loses required cover.`)}
      ${item("Limits", "The role selector labels changes for the log; it is not a login. Demo data is fictional.")}
    </div>`;
  };
})();

/* Ranked worker suggestions, ripple preview and confirmation. */
(() => {
  const { money, esc } = App;
  const pick = { site: null, skill: null, date: null, list: [], ids: new Set(), preview: null };

  const names = {
    crew: "Workers", daily_wage_bill: "Daily wage bill", finish: "Forecast finish",
    slip_days: "Schedule", forecast_cost: "Forecast cost", forecast_margin: "Budget margin", health: "Health",
  };
  function show(field, value) {
    if (field === "finish") return App.date(value);
    if (field === "slip_days") return App.slip(value);
    if (field === "health") return App.pill(value);
    return field === "crew" || field === "free" ? value : money(value);
  }
  const line = (field, [a, b]) =>
    `<div class="change">${names[field] || "Free workers"}: ${show(field, a)} → <b>${show(field, b)}</b></div>`;

  function previewHtml() {
    const p = pick.preview;
    if (!p) return "";
    const sites = p.sites.map((s) => {
      const skills = s.skills_after.map((k, i) => ({ ...k, was: s.skills_before[i].have }))
        .filter((k) => k.was !== k.have)
        .map((k) => `<div class="change">${esc(k.skill)}: ${k.was}/${k.need} → <b>${k.have}/${k.need}</b></div>`);
      return `<div class="card"><h2>${esc(s.name)}</h2>${skills.join("")}
        ${Object.entries(s.changes).map(([f, v]) => line(f, v)).join("")}</div>`;
    }).join("");
    return `<h2>Ripple preview (nothing saved yet)</h2><div class="grid">${sites}
      <div class="card"><h2>Company</h2>${Object.entries(p.company).map(([f, v]) => line(f, v)).join("")}</div></div>
      <button id="confirm">Confirm move</button> <button id="cancel" class="ghost">Cancel</button>`;
  }

  function draw(view) {
    const { sites, workers } = App.state;
    const skills = [...new Set(workers.flatMap((w) => w.skills))].sort();
    view.innerHTML = `<h1>Allocate workers</h1>
      <p class="muted">Score = skill match + availability + nearness − harm to the source site.</p>
      <form id="find" class="card form">
        <label class="field">Destination site<select name="site">${App.options(sites, (s) => s.id, (s) => s.name, pick.site)}</select></label>
        <label class="field">Skill needed<select name="skill">${App.options(skills, (s) => s, (s) => s, pick.skill)}</select></label>
        <label class="field">Start date<input type="date" name="date" required value="${esc(pick.date)}"></label>
        <button>Find workers</button>
      </form>
      <div class="card" style="margin:16px 0">${App.table(["", "Worker", "Score", "Why", "Daily rate"],
        pick.list.map((w) => `<tr><td><input type="checkbox" class="pick" data-id="${w.id}"
          aria-label="Select ${esc(w.name)}" ${pick.ids.has(w.id) ? "checked" : ""}></td>
          <td>${esc(w.name)}<br><span class="pill ${w.free ? "green" : "amber"}">${w.free ? "Free" : "Busy"}</span></td>
          <td><b>${w.score}</b></td><td class="muted">${w.reasons.map(esc).join("<br>")}</td>
          <td>${money(w.daily_rate)}</td></tr>`))}
        <button id="preview" ${pick.ids.size ? "" : "disabled"}>Preview impact (${pick.ids.size} selected)</button></div>
      <div id="result">${previewHtml()}</div>`;
    bind(view);
  }

  async function search(view) {
    try {
      const query = new URLSearchParams({ site_id: pick.site, skill: pick.skill, date: pick.date });
      pick.list = await App.request(`/api/suggest?${query}`);
      draw(view);
    } catch (error) { App.toast(error.message, true); }
  }

  function bind(view) {
    const body = () => ({ worker_ids: [...pick.ids], site_id: Number(pick.site), date: pick.date });
    view.querySelector("#find").onsubmit = (event) => {
      event.preventDefault();
      const form = new FormData(event.target);
      Object.assign(pick, { site: form.get("site"), skill: form.get("skill"), date: form.get("date"), preview: null });
      pick.ids.clear();
      search(view);
    };
    view.querySelectorAll(".pick").forEach((box) => {
      box.onchange = () => {
        if (box.checked) pick.ids.add(Number(box.dataset.id)); else pick.ids.delete(Number(box.dataset.id));
        pick.preview = null;
        draw(view);
      };
    });
    view.querySelector("#preview").onclick = async () => {
      try {
        pick.preview = await App.request("/api/preview", body());
        draw(view);
        view.querySelector("#result").scrollIntoView({ behavior: "smooth" });
      } catch (error) { App.toast(error.message, true); }
    };
    const confirm = view.querySelector("#confirm");
    if (!confirm) return;
    view.querySelector("#cancel").onclick = () => { pick.preview = null; draw(view); };
    confirm.onclick = async () => {
      const payload = { ...body(), version: pick.preview.version };
      confirm.disabled = true;
      const done = await App.act("move", payload, "Move confirmed. Both sites and costs are updated.");
      if (done) { pick.ids.clear(); pick.list = []; location.hash = "dashboard"; }
      else confirm.disabled = false;
    };
  }

  App.views.allocate = (view, target) => {
    const [site, skill] = (target || "").split(":");
    const key = target || "";
    if (key !== pick.key) {
      pick.key = key;
      Object.assign(pick, { site: site || pick.site || 1, skill: skill ? decodeURIComponent(skill) : "Electrician",
        list: [], preview: null });
      pick.ids.clear();
    }
    pick.date = pick.date || App.state.plan_date;
    // A newer data version makes an old preview unreliable, so drop it.
    if (pick.preview && pick.preview.version !== App.state.rules.version) pick.preview = null;
    draw(view);
    if (!pick.list.length) search(view);
  };
})();

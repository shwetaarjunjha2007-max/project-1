/* Site Truth Check page and the Settings page for its thresholds. */
(() => {
  const { esc } = App;

  App.views.trust = (view) => {
    const cards = App.state.trust.map((r) => `
      <div class="card">
        <div class="row"><h2><a href="#site/${r.id}">${esc(r.name)}</a></h2>
          <span class="pill ${r.level}">${esc(r.label)}</span></div>
        <div class="score ${r.level}"><b>${r.score}</b><span>/ 100 Trust Score</span></div>
        ${r.flags.map((f) => `<div class="flag">
          <div class="row"><b>${esc(f.title)}</b><span class="pill amber">−${f.points} points</span></div>
          <p><span class="muted">Found:</span> ${esc(f.found)}</p>
          <p><span class="muted">Numbers:</span> ${esc(f.numbers)}</p>
          <p><span class="muted">Please verify:</span> ${esc(f.verify)}</p></div>`).join("")
          || '<p class="muted">No rule was triggered.</p>'}
      </div>`).join("");
    view.innerHTML = `<h1>Site Truth <em>Check</em></h1>
      <p class="muted">A flag means "needs verification". It is not proof of fraud or a mistake.
        Change the limits in <a href="#settings">Settings</a>.</p>
      <div class="grid">${cards}</div>`;
  };

  const groups = [
    ["Attendance without progress", [["trust_stall_days", "Unchanged for (days)"],
      ["trust_stall_points", "Points deducted"]]],
    ["High material use", [["trust_window_days", "Look back (days)"],
      ["trust_material_ratio", "Flag above (times estimate)"], ["trust_material_points", "Points deducted"]]],
    ["Repeated overtime", [["trust_ot_hours", "Very long day (hours)"], ["trust_ot_count", "Times to flag"],
      ["trust_ot_window_days", "Look back (days)"], ["trust_ot_points", "Points deducted"]]],
    ["Data not updated", [["trust_stale_hours", "Flag after (hours)"],
      ["trust_stale_points", "Points deducted"]]],
  ];

  App.views.settings = (view) => {
    const rules = App.state.rules;
    view.innerHTML = `<h1>Settings</h1>
      <p class="muted">Limits for the Site Truth Check. Wage and health rules are in
        <a href="#scenarios">Scenarios &amp; rules</a>.</p>
      <form id="trust-settings">
        <div class="grid">${groups.map(([title, fields]) => `<div class="card"><h2>${title}</h2>
          ${fields.map(([name, label]) => `<label class="field">${label}
            <input type="number" step="any" name="${name}" value="${rules[name]}" required></label>`).join("")}
        </div>`).join("")}</div>
        <button>Save settings</button>
      </form>`;
    view.querySelector("#trust-settings").onsubmit = async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(event.target));
      document.activeElement.blur();
      await App.act("trust-rules", data, "Settings saved. Trust scores are updated.");
    };
  };
})();

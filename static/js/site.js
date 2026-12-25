/* One site: formulas with their inputs, skills, crew, attendance, expenses and history. */
(() => {
  const { money, esc, table } = App;

  App.views.site = (view, id) => {
    const s = App.state.sites.find((x) => x.id === Number(id));
    if (!s) { view.innerHTML = '<p>Site not found. <a href="#dashboard">Back</a></p>'; return; }
    const { workers, attendance, expenses, progress, log, rules } = App.state;
    const names = new Map(workers.map((w) => [w.id, w.name]));
    const mine = (rows) => rows.filter((r) => r.site_id === s.id);
    const crew = workers.filter((w) => w.site_id === s.id && w.status === "active");
    const formula = (text) => `<div class="formula">${text}</div>`;

    view.innerHTML = `<a href="#dashboard">← Dashboard</a>
      <div class="row"><h1>${esc(s.name)}</h1>${App.pill(s.health)}</div>
      <p>${esc(s.location)} · Deadline ${App.date(s.deadline)} · ${App.stamp(s)}</p>
      <div class="grid">
        <div class="card"><h2>Money</h2>
          ${formula(`Spent = earlier spend ${money(s.opening_spent)} + wages ${money(s.wages)}
            + materials ${money(s.materials)} = <b>${money(s.spent)}</b>`)}
          ${formula(`Earned value = ${s.progress}% × ${money(s.budget)} = <b>${money(s.earned_value)}</b>`)}
          ${formula(`CPI = ${money(s.earned_value)} ÷ ${money(s.spent)} = <b>${s.cpi.toFixed(2)}</b>`)}
          <p class="muted">Green from ${rules.cpi_green}; red below ${rules.cpi_red}.</p></div>
        <div class="card"><h2>Forecast</h2>
          ${formula(`Cost = spent ${money(s.spent)} + labour left ${money(s.labour_left)}
            + materials left ${money(s.material_left)} + overhead ${money(s.overhead_left)}
            = <b>${money(s.forecast_cost)}</b>`)}
          ${formula(`Margin = ${money(s.budget)} − ${money(s.forecast_cost)} = <b>${money(s.forecast_margin)}</b>`)}
          <p>Finish: <b>${App.date(s.finish)}</b> (${App.slip(s.slip_days)})
          ${s.delay_days ? `<br><span class="pill amber">${s.delay_days}-day stoppage applied</span>` : ""}</p></div>
        <div class="card"><h2>Skills on ${App.date(App.state.plan_date)}</h2>
          ${table(["Skill", "Need", "Have", ""], s.skills.map((k) => `<tr><td>${esc(k.skill)}</td>
            <td>${k.need}</td><td>${k.have}</td><td>${k.have >= k.need ? '<span class="pill green">Covered</span>'
              : `<a href="#allocate/${s.id}:${encodeURIComponent(k.skill)}">Find workers</a>`}</td></tr>`))}
          <p class="muted">Daily wage bill: ${money(s.daily_wage_bill)}</p></div>
      </div>
      <div class="card"><h2>Crew (${crew.length})</h2>${table(["Name", "Skills", "Daily rate", "Last change"],
        crew.map((w) => `<tr><td>${esc(w.name)}</td><td>${esc(w.skills.join(", "))}</td>
          <td>${money(w.daily_rate)}</td><td>${App.stamp(w)}</td></tr>`))}</div>
      <div class="grid">
        <div class="card"><h2>Recent attendance</h2>${table(["Date", "Worker", "Hours", "Wage"],
          mine(attendance).slice(-10).reverse().map((a) => `<tr><td>${App.date(a.date)}</td>
          <td>${esc(names.get(a.worker_id))}</td><td>${a.hours}</td><td>${money(a.wage)}</td></tr>`))}</div>
        <div class="card"><h2>Recent expenses</h2>${table(["Date", "Item", "Qty × price", "Amount"],
          mine(expenses).slice(-10).reverse().map((e) => `<tr><td>${App.date(e.date)}</td><td>${esc(e.item)}</td>
          <td>${e.qty} × ${money(e.unit_price)}</td><td>${money(e.amount)}</td></tr>`))}</div>
        <div class="card"><h2>Progress history</h2>${table(["Date", "Done", "Updated"],
          mine(progress).slice(-6).reverse().map((p) => `<tr><td>${App.date(p.date)}</td><td>${p.percent}%</td>
          <td>${App.stamp(p)}</td></tr>`))}</div>
        <div class="card"><h2>Site change log</h2>${mine(log).slice(0, 8).map((l) =>
          `<p><b>${esc(l.action)}</b> <span class="muted">${esc(l.who)}</span><br>${esc(l.detail)}</p>`).join("")
          || '<p class="muted">No changes yet.</p>'}</div>
      </div>`;
  };
})();

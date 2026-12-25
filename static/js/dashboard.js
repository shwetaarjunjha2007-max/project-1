/* Company overview: totals, alerts, site cards and a progress-versus-spend chart. */
(() => {
  const { money, esc } = App;

  function alerts(sites) {
    const list = [];
    sites.forEach((s) => {
      const gaps = s.skills.filter((k) => k.have < k.need)
        .map((k) => `${k.skill} × ${k.need - k.have}`).join(", ");
      if (gaps) list.push(["", `${s.name} is short of ${gaps} from ${App.date(App.state.plan_date)}.`]);
      if (s.health === "red") list.push(["red", `${s.name} is critical: CPI ${s.cpi.toFixed(2)}, ${App.slip(s.slip_days)}.`]);
    });
    return list.map(([kind, text]) => `<div class="alert ${kind}">${esc(text)}</div>`).join("")
      || '<p class="muted">No open alerts.</p>';
  }

  // Grouped bars: share of work done against share of budget spent, per site.
  function chart(sites) {
    const width = 340, row = 46;
    const bars = sites.map((s, i) => {
      const spent = s.spent / s.budget * 100, y = i * row + 6;
      const size = (pct) => Math.min(pct, 100) * 2;
      return `<text x="0" y="${y + 18}">${esc(s.name.split(" - ")[0])}</text>
        <rect x="70" y="${y}" width="${size(s.progress)}" height="13" rx="4" fill="#62294f"/>
        <text x="${76 + size(s.progress)}" y="${y + 11}">${s.progress}% done</text>
        <rect x="70" y="${y + 17}" width="${size(spent)}" height="13" rx="4" fill="#f4b394"/>
        <text x="${76 + size(spent)}" y="${y + 28}">${spent.toFixed(0)}% spent</text>`;
    }).join("");
    return `<svg class="chart" viewBox="0 0 ${width} ${sites.length * row + 8}" role="img"
      aria-label="Progress compared with budget spent for each site">${bars}</svg>`;
  }

  App.views.dashboard = (view) => {
    const { sites, totals, log } = App.state;
    const kpi = (label, value, note) =>
      `<div class="card kpi"><span class="muted">${label}</span><b>${value}</b><span class="muted">${note}</span></div>`;
    view.innerHTML = `<h1>Company <em>dashboard</em></h1>
      <p class="muted">Every number below is recalculated from the same records.</p>
      <div class="grid kpis">
        ${kpi("Total budget", money(totals.budget), `${sites.length} sites`)}
        ${kpi("Spent to date", money(totals.spent), `${money(totals.remaining)} remaining`)}
        ${kpi("Forecast at completion", money(totals.forecast_cost),
          totals.forecast_margin >= 0 ? `${money(totals.forecast_margin)} under budget`
            : `${money(-totals.forecast_margin)} over budget`)}
        ${kpi("Workforce", totals.workers, `${totals.free} free on ${App.date(App.state.plan_date)}`)}
      </div>
      <div class="grid">${sites.map((s) => `
        <a class="card site-card ${s.health}" href="#site/${s.id}">
          <div class="row"><h2>${esc(s.name)}</h2>${App.pill(s.health)}</div>
          <div class="row muted"><span>Progress ${s.progress}%</span><span>Planned ${s.planned_progress}%</span></div>
          <div class="bar"><i style="width:${s.progress}%"></i></div>
          <div class="row muted"><span>Spent ${money(s.spent)}</span><span>of ${money(s.budget)}</span></div>
          <div class="bar"><i class="money" style="width:${Math.min(s.spent / s.budget * 100, 100)}%"></i></div>
          <div class="row"><span>CPI <b>${s.cpi.toFixed(2)}</b></span><span>${s.crew} workers</span></div>
          <div>${App.slip(s.slip_days)}</div>
          <div>${App.stamp(s)}</div>
        </a>`).join("")}</div>
      <div class="grid">
        <div class="card"><h2>Progress vs spend</h2>${chart(sites)}</div>
        <div class="card"><h2>Needs attention</h2>${alerts(sites)}</div>
        <div class="card feature"><h2>Latest changes</h2>${log.slice(0, 6).map((l) =>
          `<p><b>${esc(l.action)}</b> <span class="muted">by ${esc(l.who)}</span><br>${esc(l.detail)}</p>`).join("")}</div>
      </div>`;
  };
})();

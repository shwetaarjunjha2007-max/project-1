/* Supervisor entry with large buttons. Saved on the phone first, synced when online. */
(() => {
  const { esc } = App;
  const KEY = "nirmaan-queue";
  let chosen = null;
  let busy = false;

  const read = () => {
    try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch (error) { return []; }
  };
  const write = (queue) => {
    try { localStorage.setItem(KEY, JSON.stringify(queue)); }
    catch (error) { App.toast("This browser cannot store offline entries.", true); }
  };

  // Send queued entries. Each has an id, so a re-send is never counted twice.
  App.flush = async () => {
    const queue = read().filter((e) => !e.error);
    if (busy || !queue.length) return;
    busy = true;
    try {
      const { results } = await App.request("/api/sync", { entries: queue });
      const byId = new Map(results.map((r) => [r.client_id, r]));
      write(read().filter((e) => !byId.get(e.client_id)?.ok)
        .map((e) => (byId.has(e.client_id) ? { ...e, error: byId.get(e.client_id).error } : e)));
      await App.refresh();
      const failed = results.filter((r) => !r.ok).length;
      App.toast(failed ? `${failed} entry rejected. See the list below.` : "Entries synced.", failed > 0);
    } finally { busy = false; }
  };

  function save(type, data, label) {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    write([...read(), { client_id: id, type, data, label }]);
    App.toast("Saved on this device. Syncing when online.");
    App.render();
    App.flush().catch(() => App.toast("No connection. The entry is kept safely."));
  }

  App.views.field = (view) => {
    const { sites, workers, materials, rules } = App.state;
    if (!sites.some((s) => s.id === chosen)) chosen = sites[0].id;
    const crew = workers.filter((w) => w.status === "active" && App.state.allocations.some((a) =>
      a.worker_id === w.id && a.site_id === chosen && a.from_date <= rules.today &&
      (!a.to_date || a.to_date >= rules.today)));
    const queue = read();
    view.innerHTML = `<h1>Field entry</h1><p class="muted">Works with a weak signal: save now, sync later.</p>
      <label class="field">Site<select id="site">${App.options(sites, (s) => s.id, (s) => s.name, chosen)}</select></label>
      <div class="grid">
        <form id="attendance" class="card"><h2>Attendance</h2>
          <label class="field">Worker<select name="worker">${App.options(crew, (w) => w.id, (w) => `${w.name} (${w.skills[0]})`)}</select></label>
          <label class="field">Date<input type="date" name="date" required value="${esc(rules.today)}" max="${esc(rules.today)}"></label>
          <label class="field">Hours<input type="number" name="hours" min="0.5" max="16" step="0.5" value="9" required></label>
          <p></p><button class="big" ${crew.length ? "" : "disabled"}>Save attendance</button></form>
        <form id="expense" class="card"><h2>Material used</h2>
          <label class="field">Material<select name="item">${App.options(materials, (m) => m.item,
            (m) => `${m.item} (₹${m.price} per ${m.unit})`)}</select></label>
          <label class="field">Quantity<input type="number" name="qty" min="0.1" step="any" required></label>
          <p></p><button class="big">Save material</button></form>
        <form id="progress" class="card"><h2>Progress</h2>
          <label class="field">Work completed (%)<input type="number" name="percent" min="0" max="100" step="0.1" required></label>
          <p></p><button class="big">Update progress</button><p class="muted">Needs a connection.</p></form>
      </div>
      <div class="card"><h2>Waiting to sync (${queue.length})</h2>${App.table(["Entry", "Status", ""],
        queue.map((e) => `<tr><td>${esc(e.label)}</td><td>${e.error ? `<span class="pill red">${esc(e.error)}</span>`
          : '<span class="pill amber">Pending</span>'}</td>
          <td><button class="ghost" data-drop="${esc(e.client_id)}">Remove</button></td></tr>`))}</div>`;

    const site = sites.find((s) => s.id === chosen);
    view.querySelector("#site").onchange = (event) => { chosen = Number(event.target.value); App.render(); };
    const on = (id, handler) => {
      view.querySelector(id).onsubmit = (event) => {
        event.preventDefault();
        const form = new FormData(event.target);
        document.activeElement.blur();
        handler(form);
      };
    };
    on("#attendance", (f) => {
      const worker = crew.find((w) => w.id === Number(f.get("worker")));
      save("attendance", { worker_id: worker.id, site_id: chosen, date: f.get("date"), hours: f.get("hours") },
        `${worker.name}: ${f.get("hours")} h on ${f.get("date")} at ${site.name}`);
    });
    on("#expense", (f) => save("expense", { site_id: chosen, item: f.get("item"), qty: f.get("qty") },
      `${f.get("qty")} × ${f.get("item")} at ${site.name}`));
    on("#progress", (f) => App.act("progress", { site_id: chosen, percent: f.get("percent") }));
    view.querySelectorAll("[data-drop]").forEach((button) => {
      button.onclick = () => { write(read().filter((e) => e.client_id !== button.dataset.drop)); App.render(); };
    });
  };
})();

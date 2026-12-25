/* Shared state, server calls, routing and small display helpers. */
const App = {
  state: null,
  views: {},

  // Escape every value that goes into HTML, so typed names cannot inject markup.
  esc(value) {
    return String(value ?? "").replace(/[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  },
  money(value) {
    return (value < 0 ? "-" : "") + "₹" + Math.abs(Math.round(value)).toLocaleString("en-IN");
  },
  date(iso) {
    if (!iso) return "Not finishing";
    return new Date(iso + "T00:00:00").toLocaleDateString("en-GB",
      { day: "numeric", month: "short", year: "numeric" });
  },
  slip(days) {
    if (days === null) return "Never finishes with this crew";
    const unit = Math.abs(days) === 1 ? "working day" : "working days";
    if (days > 0) return `${days} ${unit} late`;
    return days === 0 ? "On the deadline" : `${-days} ${unit} early`;
  },
  pill(health) {
    const label = { green: "On track", amber: "At risk", red: "Critical" }[health];
    return `<span class="pill ${health}">${label}</span>`;
  },
  // "Last updated by / when", with a warning when the record is old.
  stamp(record) {
    const at = new Date(record.updated_at);
    const stale = (Date.now() - at.getTime()) / 36e5 > App.state.rules.stale_hours;
    return `<span class="muted">Updated ${App.esc(at.toLocaleString("en-GB",
      { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }))}
      by ${App.esc(record.updated_by)}</span> ${stale ? '<span class="pill amber">Stale data</span>' : ""}`;
  },
  options(items, value, label, selected) {
    return items.map((i) => `<option value="${App.esc(value(i))}" ${
      String(value(i)) === String(selected) ? "selected" : ""}>${App.esc(label(i))}</option>`).join("");
  },
  table(headings, rows) {
    return `<div class="table-wrap"><table><thead><tr>${headings.map((h) => `<th>${h}</th>`).join("")}
      </tr></thead><tbody>${rows.join("") ||
      `<tr><td colspan="${headings.length}" class="muted">Nothing here yet.</td></tr>`}</tbody></table></div>`;
  },
  toast(message, bad) {
    const box = document.getElementById("toast");
    box.textContent = message;
    box.className = "show" + (bad ? " bad" : "");
    clearTimeout(App.toastTimer);
    App.toastTimer = setTimeout(() => { box.className = ""; }, 3500);
  },

  async request(url, payload) {
    const options = payload ? { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ who: document.getElementById("who").value, ...payload }) } : {};
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Request failed.");
    return data;
  },
  async act(name, payload, message) {
    try {
      await App.request(`/api/action/${name}`, payload);
      await App.refresh();
      App.toast(message || "Saved. All screens are updated.");
      return true;
    } catch (error) {
      App.toast(error.message, true);
      return false;
    }
  },

  async refresh() {
    App.state = await App.request("/api/state");
    App.render();
  },
  render() {
    const [name, id] = location.hash.slice(1).split("/");
    const key = App.views[name] ? name : "dashboard";
    const view = document.getElementById("view");
    App.dirty = false;
    App.views[key](view, id);
    document.getElementById("asof").textContent =
      `Demo date ${App.date(App.state.rules.today)} · data version ${App.state.rules.version}`;
    document.querySelectorAll("#nav a").forEach((a) =>
      a.classList.toggle("active", a.getAttribute("href") === "#" + (key === "site" ? "dashboard" : key)));
  },
  // Poll for changes made on other devices. Half-filled forms are never overwritten.
  async poll() {
    const badge = document.getElementById("live");
    try {
      const { version } = await App.request("/api/version");
      badge.textContent = "Live"; badge.className = "pill ok";
      if (App.state && version !== App.state.rules.version) {
        if (!App.dirty) await App.refresh();
        else { badge.textContent = "New data available"; badge.className = "pill amber"; }
      } else if (!App.state) await App.refresh();
      if (App.flush) await App.flush();
    } catch (error) {
      badge.textContent = "Offline"; badge.className = "pill red";
    }
  },
  start() {
    window.addEventListener("hashchange", () => App.state && App.render());
    document.getElementById("view").addEventListener("input", (event) => {
      if (event.target.closest("form")) App.dirty = true;
    });
    App.refresh().catch(() => App.toast("Cannot reach the server.", true));
    setInterval(App.poll, 3000);
  },
};

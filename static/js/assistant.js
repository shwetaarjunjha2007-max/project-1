/* Chat panel for the Smart Assistant. It only asks questions; it never writes data. */
(() => {
  const { esc } = App;
  const EXAMPLES = ["Which site is at risk?", "Why is Site B amber?", "Who can fill the electrician gap?",
    "How much budget is left?", "Why is the trust score low?", "What should I do today?"];
  const panel = document.getElementById("chat");
  const opener = document.getElementById("chat-open");
  const log = document.getElementById("chat-log");
  const chips = document.getElementById("chat-chips");
  const form = document.getElementById("chat-form");

  function add(html, who) {
    const bubble = document.createElement("div");
    bubble.className = `bubble ${who}`;
    bubble.innerHTML = html;
    log.appendChild(bubble);
    // Show the start of a long answer, not its end.
    log.scrollTop = who === "bot" ? bubble.offsetTop - log.offsetTop - 8 : log.scrollHeight;
  }

  async function ask(question) {
    add(esc(question), "me");
    try {
      const reply = await App.request("/api/ask", { question });
      const next = reply.next ? `<div class="next"><b>Next step:</b> ${esc(reply.next)}
        ${reply.link ? `<a href="#${encodeURI(reply.link)}">Open</a>` : ""}</div>` : "";
      add(esc(reply.text) + next, "bot");
    } catch (error) {
      add("I cannot reach the app server. Please check that it is running, then ask again.", "bot");
    }
  }

  function toggle(open) {
    panel.hidden = !open;
    opener.hidden = open;
    opener.setAttribute("aria-expanded", String(open));
    if (open && !log.children.length) add("Hello. Ask me about sites, workers, budget or trust scores.", "bot");
  }

  chips.innerHTML = EXAMPLES.map((q) => `<button type="button" class="chip">${esc(q)}</button>`).join("");
  chips.querySelectorAll("button").forEach((b) => { b.onclick = () => ask(b.textContent); });
  opener.onclick = () => toggle(true);
  document.getElementById("chat-close").onclick = () => toggle(false);
  // On a phone the panel covers the page, so close it when a link is followed.
  log.addEventListener("click", (event) => {
    if (event.target.closest("a") && window.innerWidth <= 820) toggle(false);
  });
  form.onsubmit = (event) => {
    event.preventDefault();
    const question = form.elements.q.value.trim();
    if (!question) return;
    form.reset();
    ask(question);
  };
})();

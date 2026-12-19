// Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
// An upload's page: while it runs, ask the console for its progress once a second and redraw the steps. No logic: the server's view only.
(function () {
  const root = document.getElementById("acq");
  if (!root || root.dataset.state !== "RUNNING") return;
  const id = root.dataset.id;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const title = (s) => s.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
  let delay = 1000;
  async function tick() {
    try {
      const r = await fetch(`/dock/${encodeURIComponent(id)}/progress`, {headers: {Accept: "application/json"}, credentials: "same-origin"});
      if (r.status === 401) { location.reload(); return; }
      if (!r.ok) throw new Error(String(r.status));
      const a = await r.json();
      delay = 1000;
      const st = document.getElementById("acq-state");
      st.textContent = a.state.toLowerCase();
      st.className = "badge b-" + a.state.toLowerCase();
      if (a.edition) document.getElementById("acq-edition").textContent = "@" + a.edition.split("@").pop();
      document.getElementById("acq-steps").innerHTML = a.steps.map((s) =>
        `<li class="t-${esc(s.state.toLowerCase())}" data-step="${esc(s.step)}"><b>${esc(title(s.step))}</b> <span class="badge b-${esc(s.state.toLowerCase())}">${esc(s.state.toLowerCase())}</span>` +
        (s.node ? ` <span class="muted small">on ${esc(s.node)}</span>` : "") + (s.doneAt ? ` <span class="mono small">${esc(s.doneAt.slice(11, 19))}</span>` : "") +
        (s.planned ? ` <span class="muted small">arrives in Sprint ${esc(String(s.planned).replace("S", ""))}</span>` : "") + "</li>").join("");
      if (a.state !== "RUNNING") {
        document.getElementById("acq-follow").hidden = true;
        if (a.error) location.reload();
        return;
      }
    } catch (e) {
      delay = Math.min(delay * 2, 10000);           // a console or server restarting: back off, keep following
    }
    setTimeout(tick, delay);
  }
  setTimeout(tick, delay);
})();

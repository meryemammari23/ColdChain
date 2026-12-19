// Cold Chain – tableau de bord
const $ = (id) => document.getElementById(id);
const BLUE = "#2563EB", RED = "#DC2626";
const REFRESH_MS = 5000;
let windowMin = 60, chart = null, currentIncidentId = null;
const state = { latest: null, incident: null, pred: null };

const fmt = (iso) => (iso ? new Date(iso).toLocaleString("fr-FR") : "–");
const inRange = (t) => t >= TEMP_MIN && t <= TEMP_MAX; const SPAN = TEMP_MAX + (TEMP_MAX - TEMP_MIN) * 0.5; const pct = (v) => (v / SPAN * 100).toFixed(1) + "%"; document.addEventListener("DOMContentLoaded", () => { const r = document.querySelector(".range"); if (r) r.style.background = "linear-gradient(90deg,#DBEAFE 0 " + pct(TEMP_MIN) + ",#BBF7D0 " + pct(TEMP_MIN) + " " + pct(TEMP_MAX) + ",#FEE2E2 " + pct(TEMP_MAX) + ")"; const m = document.getElementById("range-max"); if (m) m.textContent = Math.round(SPAN) + "+"; });
function age(sec) {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h} h ${m} min` : m ? `${m} min ${s} s` : `${s} s`;
}
async function getJSON(url) {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(url + " → " + r.status);
  return r.json();
}

// ---------- Mesure ----------
async function loadLatest() {
  try {
    const d = await getJSON("/latest/");
    state.latest = d;
    const t = Number(d.temperature), h = Number(d.humidity);
    $("temp").innerHTML = `${t.toFixed(1)} <small>°C</small>`;
    $("temp").className = "kpi " + (inRange(t) ? "t-ok" : "t-bad");
    $("temp-badge").textContent = inRange(t) ? "Conforme" : t > TEMP_MAX ? "Trop chaud" : "Trop froid";
    $("temp-badge").className = "badge " + (inRange(t) ? "b-ok" : "b-bad");
    $("temp-pin").style.left = Math.min(100, Math.max(0, t / SPAN * 100)) + "%";     // échelle 0–10 °C
    $("hum").innerHTML = `${h.toFixed(1)} <small>%</small>`;
    const dt = new Date(d.timestamp), a = (Date.now() - dt.getTime()) / 1000;
    $("last-time").textContent = dt.toLocaleTimeString("fr-FR");
    $("last-age").textContent = "il y a " + age(a);
    $("live").textContent = a > 120 ? "Capteur muet" : "En direct";
    $("live").className = "badge " + (a > 120 ? "b-warn" : "b-ok");
  } catch (e) { state.latest = null; $("last-age").textContent = "Aucune mesure reçue"; }
}

// ---------- Incident + escalade ----------
const draftKey = (op) => `cc_draft_${currentIncidentId}_${op}`;
const readDraft = (op) => { try { return localStorage.getItem(draftKey(op)); } catch (e) { return null; } };
const writeDraft = (op, v) => { try { localStorage.setItem(draftKey(op), v); } catch (e) {} };
const clearDraft = (op) => { try { localStorage.removeItem(draftKey(op)); } catch (e) {} };

function renderStep(n, inc) {
  const box = $("op" + n), reached = inc && inc.is_open && inc.counter > [0, 0, 3, 6][n];
  box.classList.toggle("locked", !reached);
  box.querySelector(".op-body").classList.toggle("hidden", !reached);
  const st = $(`op${n}_ack_status`);
  if (!reached) { box.classList.remove("active", "done"); st.textContent = inc && inc.is_open ? "Pas encore appelé" : "En attente"; st.className = "badge b-mute"; return; }
  const ack = inc[`op${n}_ack`], by = inc[`op${n}_by_name`], at = inc[`op${n}_saved_at`];
  box.classList.toggle("done", !!ack); box.classList.toggle("active", !ack);
  st.textContent = ack ? "Accusé ✓" : "Appelé – à valider"; st.className = "badge " + (ack ? "b-ok" : "b-bad");
  const ta = $(`op${n}_comment`), cb = $(`op${n}_ack`);
  if (document.activeElement !== ta) { const dr = readDraft(n); ta.value = dr !== null ? dr : inc[`op${n}_comment`] || ""; }
  if (!cb.dataset.dirty) cb.checked = !!ack;
  $(`op${n}_sig`).textContent = by ? `Signé par ${by} le ${fmt(at)}` : "Pas encore validé";
}

async function loadIncident() {
  try {
    const inc = await getJSON("/incident/status/");
    state.incident = inc;
    const b = $("incident-badge");
    $("incident-counter").textContent = inc.counter || 0;
    if (!inc.is_open) {
      currentIncidentId = null;
      b.textContent = "Aucun incident"; b.className = "badge b-ok";
      $("incident-status").textContent = "Pas d’incident – température dans la plage";
      $("incident-since").textContent = "–";
    } else {
      currentIncidentId = inc.id;
      b.textContent = `Incident #${inc.id} en cours`; b.className = "badge b-bad";
      $("incident-status").textContent = `Température hors plage · max ${inc.max_temp} °C / min ${inc.min_temp} °C`;
      $("incident-since").textContent = fmt(inc.start_at);
    }
    [1, 2, 3].forEach((n) => renderStep(n, inc));
  } catch (e) { console.log(e); }
}

function bindSteps() {
  [1, 2, 3].forEach((n) => {
    const ta = $(`op${n}_comment`), cb = $(`op${n}_ack`), btn = $(`op${n}_save`);
    ta.addEventListener("input", () => writeDraft(n, ta.value));
    cb.addEventListener("change", () => { cb.dataset.dirty = "1"; });
    if (!btn) return;
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        await postJSON("/incident/update/", { op: n, ack: cb.checked, comment: ta.value.trim() });
        clearDraft(n); delete cb.dataset.dirty; await loadIncident();
      } catch (err) { alert(err.message); }
      btn.disabled = false;
    });
  });
}

// ---------- IA prédictive ----------
async function loadAI() {
  try {
    const p = await getJSON("/ai/prediction/");
    state.pred = p;
    const cls = { faible: "b-ok", moyen: "b-warn", eleve: "b-bad", incident: "b-bad" };
    $("ai-message").textContent = p.message;
    if (p.ok) {
      $("ai-badge").textContent = "Risque : " + p.risk; $("ai-badge").className = "badge " + (cls[p.risk_level] || "b-mute");
      $("ai-slope").textContent = `${p.slope_per_min > 0 ? "+" : ""}${p.slope_per_min} °C/min`;
      $("ai-f10").textContent = p.forecast_10min + " °C"; $("ai-f30").textContent = p.forecast_30min + " °C";
      $("ai-r2").textContent = p.r2 + (p.trend_ok ? " · tendance nette" : " · pas de tendance");
    } else {
      $("ai-badge").textContent = "Données insuffisantes"; $("ai-badge").className = "badge b-mute";
      ["ai-slope", "ai-f10", "ai-f30", "ai-r2"].forEach((id) => ($(id).textContent = "–"));
    }
    const ul = $("ai-anoms"); ul.innerHTML = "";
    (p.anomalies || []).forEach((a) => { const li = document.createElement("li"); li.textContent = a; ul.appendChild(li); });
    $("ai-anoms-box").classList.toggle("hidden", !(p.anomalies || []).length);
  } catch (e) { console.log(e); }
}

// ---------- Bandeau d'état ----------
function renderHero() {
  const hero = $("hero"), L = state.latest, I = state.incident, P = state.pred;
  let cls = "s-ok", txt = "Conforme", why = `Température dans la plage ${TEMP_MIN}–${TEMP_MAX} °C.`;
  if (!L) { cls = "s-idle"; txt = "En attente"; why = "Aucune mesure reçue pour l'instant."; }
  else if (I && I.is_open) { cls = "s-bad"; txt = `Incident #${I.id}`; why = `${I.counter} mesure(s) hors plage – escalade niveau ${I.counter > 6 ? 3 : I.counter > 3 ? 2 : 1}.`; }
  else if (P && P.ok && P.risk_level === "eleve") { cls = "s-warn"; txt = "Risque prévu par l'IA"; why = P.message; }
  else if ((Date.now() - new Date(L.timestamp).getTime()) / 1000 > 120) { cls = "s-warn"; txt = "Capteur muet"; why = "Aucune mesure depuis plus de 2 min : vérifier l'ESP8266."; }
  hero.className = "card hero " + cls; $("hero-state").textContent = txt; $("hero-why").textContent = why;
}

// ---------- Graphique ----------
async function drawChart() {
  const d = await getJSON(`/api/?minutes=${windowMin}&limit=5000`);
  const pts = toPoints(d.data, "temp");
  const now = Date.now(), xmin = now - windowMin * 60e3;
  const P = state.pred, last = pts.filter((p) => p.y !== null).slice(-1)[0];
  const trend = P && P.ok && last && (now - last.x) < GAP_MS
    ? [{ x: last.x, y: last.y }, { x: last.x + 10 * 60e3, y: P.forecast_10min }] : [];
  const xmax = Math.max(now, ...trend.map((p) => p.x));
  const ys = pts.filter((p) => p.y !== null).map((p) => p.y).concat(trend.map((p) => p.y), [TEMP_MIN, TEMP_MAX]);
  const datasets = [
    { label: "Température (°C)", data: pts, borderColor: BLUE, backgroundColor: "rgba(37,99,235,.08)", fill: false,
      pointRadius: pts.length > 60 ? 0 : 2.5, pointHoverRadius: 4, borderWidth: 2.5, tension: 0.35, spanGaps: false,
      pointBackgroundColor: (c) => (c.raw && !inRange(c.raw.y) ? RED : BLUE),
      segment: { borderColor: (c) => (!inRange(c.p0.parsed.y) || !inRange(c.p1.parsed.y) ? RED : BLUE) } },
    { label: "Tendance IA (+10 min)", data: trend, borderColor: "#64748B", borderDash: [6, 5], pointRadius: [0, 4],
      pointBackgroundColor: "#64748B", borderWidth: 2 },
  ];
  const options = {
    animation: false, maintainAspectRatio: false, parsing: false, normalized: true,
    interaction: { mode: "nearest", intersect: false },
    scales: {
      x: { type: "linear", min: xmin, max: xmax, ticks: { maxTicksLimit: 8, callback: (v) => timeTick(v, xmax - xmin) }, grid: { display: false } },
      y: { suggestedMin: Math.floor(Math.min(...ys) - 1), suggestedMax: Math.ceil(Math.max(...ys) + 1), title: { display: true, text: "°C" }, grid: { color: "#F1F5F9" } },
    },
    plugins: {
      band: { min: TEMP_MIN, max: TEMP_MAX },
      legend: { position: "bottom", labels: { boxWidth: 8, usePointStyle: true, color: "#64748B" } },
      tooltip: { callbacks: { title: (it) => new Date(it[0].parsed.x).toLocaleTimeString("fr-FR"), label: (it) => ` ${it.dataset.label} : ${it.parsed.y} °C` } },
    },
  };
  if (!chart) chart = new Chart($("chart"), { type: "line", data: { datasets }, options, plugins: [bandPlugin] });
  else { chart.data.datasets = datasets; chart.options = options; chart.update("none"); }
}
document.querySelectorAll("#win button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#win button").forEach((x) => x.classList.remove("on"));
  b.classList.add("on"); windowMin = Number(b.dataset.m); drawChart();
}));

// ---------- Assistant IA ----------
function addMsg(text, who, src) {
  const div = document.createElement("div"); div.className = "msg " + who; div.textContent = text;
  if (src) { const s = document.createElement("span"); s.className = "src"; s.textContent = src; div.appendChild(s); }
  $("chat").appendChild(div); $("chat").scrollTop = $("chat").scrollHeight; return div;
}
async function ask(q) {
  if (!q) return;
  addMsg(q, "me"); const wait = addMsg("…", "bot");
  try { const r = await postJSON("/ai/chat/", { question: q }); wait.remove(); addMsg(r.answer, "bot", r.source); }
  catch (e) { wait.remove(); addMsg("Erreur : " + e.message, "bot"); }
}
$("chat-form").addEventListener("submit", (e) => { e.preventDefault(); const q = $("chat-q").value.trim(); $("chat-q").value = ""; ask(q); });
document.querySelectorAll(".chips button").forEach((b) => b.addEventListener("click", () => ask(b.textContent)));

// ---------- LED (MQTT) ----------
async function sendLed(s) {
  try { const j = await postJSON("/led/", { state: s }); $("led-status").textContent = `Commande envoyée : ${j.state}`; }
  catch (e) { $("led-status").textContent = "Erreur : " + e.message; }
}

// ---------- Boucle ----------
async function refresh() {
  await Promise.all([loadLatest(), loadIncident(), loadAI()]);
  renderHero();
  try { await drawChart(); } catch (e) { console.log(e); }
}
bindSteps(); refresh(); setInterval(refresh, REFRESH_MS);

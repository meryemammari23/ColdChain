// Page historique (température ou humidité)
let chart = null, windowMin = 1440;
async function load() {
  const r = await fetch(`/api/?minutes=${windowMin}&limit=5000`, { headers: { Accept: "application/json" } });
  const rows = (await r.json()).data;
  const pts = toPoints(rows, FIELD), vals = pts.filter((p) => p.y !== null).map((p) => p.y);
  const set = (id, v) => (document.getElementById(id).innerHTML = v === undefined ? "–" : `${v.toFixed(1)} <small>${UNIT}</small>`);
  set("s-last", vals[vals.length - 1]);
  set("s-avg", vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : undefined);
  set("s-min", vals.length ? Math.min(...vals) : undefined);
  set("s-max", vals.length ? Math.max(...vals) : undefined);
  const now = Date.now(), xmin = now - windowMin * 60e3;
  const options = {
    animation: false, maintainAspectRatio: false, parsing: false,
    scales: { x: { type: "linear", min: xmin, max: now, grid: { display: false }, ticks: { maxTicksLimit: 10, callback: (v) => timeTick(v, now - xmin) } },
              y: { title: { display: true, text: UNIT }, grid: { color: "#F1F5F9" } } },
    plugins: { band: FIELD === "temp" ? { min: TEMP_MIN, max: TEMP_MAX } : {}, legend: { display: false },
               tooltip: { callbacks: { title: (it) => new Date(it[0].parsed.x).toLocaleString("fr-FR") } } },
  };
  const out = (y) => FIELD === "temp" && (y < TEMP_MIN || y > TEMP_MAX);
  const ds = [{ label: LABEL, data: pts, borderColor: COLOR, backgroundColor: COLOR, borderWidth: 2.5,
                pointRadius: pts.length > 80 ? 0 : 2.5, tension: 0.35, spanGaps: false,
                segment: { borderColor: (c) => (out(c.p0.parsed.y) || out(c.p1.parsed.y) ? "#DC2626" : COLOR) } }];
  if (chart) chart.destroy();
  chart = new Chart(document.getElementById("chart"), { type: "line", data: { datasets: ds }, options, plugins: [bandPlugin] });
}
document.querySelectorAll("#win button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#win button").forEach((x) => x.classList.remove("on"));
  b.classList.add("on"); windowMin = Number(b.dataset.m); load();
}));
load(); setInterval(load, 15000);

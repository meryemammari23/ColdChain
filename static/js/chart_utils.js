// Outils graphiques communs : axe temporel, coupure des trous, bande 2–8 °C
const GAP_MS = 2 * 60 * 1000;      // au-delà de 2 min sans mesure : la courbe est coupée

function toPoints(rows, field) {
  const pts = [];
  let prev = null;
  rows.forEach((r) => {
    if (r[field] === null || r[field] === undefined) return;
    const x = new Date(r.dt).getTime();
    if (prev !== null && x - prev > GAP_MS) pts.push({ x: prev + 1, y: null });   // coupure
    pts.push({ x, y: r[field] });
    prev = x;
  });
  return pts;
}

function timeTick(v, spanMs) {
  const d = new Date(v);
  return spanMs > 20 * 3600e3
    ? d.toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

// Plugin : bande verte de la plage autorisée
const bandPlugin = {
  id: "band",
  beforeDatasetsDraw(chart, _a, opts) {
    if (!opts || opts.min === undefined) return;
    const { ctx, chartArea: a, scales: { y } } = chart;
    const top = y.getPixelForValue(opts.max), bot = y.getPixelForValue(opts.min);
    ctx.save();
    ctx.fillStyle = "rgba(22,163,74,.07)";
    ctx.fillRect(a.left, Math.max(top, a.top), a.right - a.left, Math.min(bot, a.bottom) - Math.max(top, a.top));
    ctx.strokeStyle = "rgba(22,163,74,.45)"; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    [top, bot].forEach((py) => { if (py >= a.top && py <= a.bottom) { ctx.beginPath(); ctx.moveTo(a.left, py); ctx.lineTo(a.right, py); ctx.stroke(); } });
    ctx.restore();
  },
};

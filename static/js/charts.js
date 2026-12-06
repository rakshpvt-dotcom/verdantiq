import { esc } from "./api.js";

export function renderLineForecastChart(containerSelector, points, forecast, opts) {
  const box = document.querySelector(containerSelector);
  if (!box) return;
  if (!points || points.length === 0) {
    box.className = "chart-box empty-chart";
    box.textContent = "No data to plot";
    return;
  }
  box.className = "chart-box";

  const measuredVals = points.map((p) => Number(p[opts.valueKey]));
  const forecastVals = (forecast || []).map(Number);
  const allVals = [...measuredVals, ...forecastVals];
  const maxV = Math.max(...allVals, 1) * 1.12;
  const minV = Math.max(0, Math.min(...allVals) * 0.85);
  const span = Math.max(maxV - minV, 1);

  const w = 360;
  const h = 165;
  const padL = 36;
  const padR = 12;
  const padT = 14;
  const padB = 24;
  const totalN = measuredVals.length + forecastVals.length;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const xAt = (idx) => (totalN <= 1 ? padL + plotW / 2 : padL + (idx / (totalN - 1)) * plotW);
  const yAt = (val) => padT + plotH - ((val - minV) / span) * plotH;

  const measuredPts = measuredVals.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(" ");
  let forecastLine = "";
  if (forecastVals.length > 0) {
    const startIdx = measuredVals.length - 1;
    const fPts = [
      `${xAt(startIdx).toFixed(1)},${yAt(measuredVals[startIdx]).toFixed(1)}`,
      ...forecastVals.map((v, i) => `${xAt(measuredVals.length + i).toFixed(1)},${yAt(v).toFixed(1)}`),
    ].join(" ");
    forecastLine = `<polyline fill="none" stroke="${opts.forecastColor}" stroke-width="2" stroke-dasharray="5 4" points="${fPts}" />`;
  }

  const dots = points
    .map((p, i) => {
      const isSpike = Boolean(p.unusual);
      const cx = xAt(i).toFixed(1);
      const cy = yAt(Number(p[opts.valueKey])).toFixed(1);
      const fill = isSpike ? "#ef4444" : opts.color;
      const r = isSpike ? 4.8 : 2.8;
      return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}" stroke="rgba(255,255,255,0.65)" stroke-width="0.8"><title>${esc(p.date)}: ${esc(p[opts.valueKey])} ${esc(opts.unit)}${isSpike ? " (Unusual >2σ)" : ""}</title></circle>`;
    })
    .join("");

  const firstDate = points[0].date;
  const lastDate = points[points.length - 1].date;

  box.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="170" role="img" aria-label="${esc(opts.label)}">
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}" stroke="var(--chart-axis)" />
      <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="var(--chart-axis)" />
      <text x="${padL - 5}" y="${padT + 8}" text-anchor="end" font-size="9.5" fill="var(--text-secondary)">${maxV.toFixed(0)}</text>
      <text x="${padL - 5}" y="${h - padB}" text-anchor="end" font-size="9.5" fill="var(--text-secondary)">${minV.toFixed(0)}</text>
      <text x="${padL}" y="${h - 6}" font-size="9.5" fill="var(--text-secondary)">${esc(firstDate)}</text>
      <text x="${xAt(measuredVals.length - 1).toFixed(1)}" y="${h - 6}" text-anchor="middle" font-size="9.5" fill="var(--text-secondary)">${esc(lastDate)}</text>
      ${forecastVals.length ? `<text x="${w - padR}" y="${h - 6}" text-anchor="end" font-size="9.5" fill="var(--text-secondary)">+7d</text>` : ""}
      <polyline class="chart-line-anim" fill="none" stroke="${opts.color}" stroke-width="2.2" points="${measuredPts}" />
      ${forecastLine}
      ${dots}
    </svg>
    <div class="chart-legend">
      <span><span class="legend-dot" style="background:${opts.color}"></span>Measured (${esc(opts.unit)})</span>
      <span><span class="legend-dot" style="background:${opts.forecastColor}"></span>7-Day Forecast</span>
      ${opts.showAnomalyLegend ? '<span><span class="legend-dot" style="background:#ef4444"></span>Unusual (&gt;2σ)</span>' : ""}
    </div>
  `;
}

export function renderEwasteChart(ew) {
  const box = document.querySelector("#chartEwaste");
  if (!box) return;
  if (!ew || !ew.total) {
    box.className = "chart-box empty-chart";
    box.textContent = "No data to plot";
    return;
  }
  box.className = "chart-box";
  const items = [
    { label: "Reuse (Working)", count: ew.pathways.Reuse || 0, color: "linear-gradient(90deg, #10b981, #34d399)" },
    { label: "Repair (Repairable)", count: ew.pathways.Repair || 0, color: "linear-gradient(90deg, #64748b, #cbd5e1)" },
    { label: "Recycle (Broken)", count: ew.pathways.Recycle || 0, color: "linear-gradient(90deg, #475569, #94a3b8)" },
  ];
  box.innerHTML = `
    <div class="pathway-bars">
      ${items
        .map((it, idx) => {
          const pct = ew.total ? Math.round((it.count / ew.total) * 100) : 0;
          return `
            <div>
              <div class="bar-row-head">
                <span>${esc(it.label)}</span>
                <span>${it.count} devices (${pct}%)</span>
              </div>
              <div class="bar-track">
                <div class="bar-fill bar-fill-anim" style="width:${pct}%; background:${it.color}; --bar-i:${idx}"></div>
              </div>
            </div>
          `;
        })
        .join("")}
      <p class="muted small" style="margin:4px 0 0">
        Recovered: <strong>${ew.recovered}</strong> / ${ew.total} devices
      </p>
    </div>
  `;
}

export function renderWasteFinderChart(wf) {
  const box = document.querySelector("#chartWasteFinder");
  if (!box) return;
  if (!wf || !wf.total) {
    box.className = "chart-box empty-chart";
    box.textContent = "No waste drop-offs logged yet";
    return;
  }
  box.className = "chart-box";
  const entries = Object.entries(wf.by_category || {});
  const palette = [
    "linear-gradient(90deg, #10b981, #34d399)",
    "linear-gradient(90deg, #0d9488, #2dd4bf)",
    "linear-gradient(90deg, #d97706, #fbbf24)",
    "linear-gradient(90deg, #64748b, #94a3b8)",
  ];
  box.innerHTML = `
    <div class="pathway-bars">
      ${entries
        .map(([cat, count], idx) => {
          const pct = wf.total ? Math.round((count / wf.total) * 100) : 0;
          return `
            <div>
              <div class="bar-row-head">
                <span>${esc(cat)}</span>
                <span>${count} item(s) (${pct}%)</span>
              </div>
              <div class="bar-track">
                <div class="bar-fill bar-fill-anim" style="width:${pct}%; background:${palette[idx % palette.length]}; --bar-i:${idx}"></div>
              </div>
            </div>
          `;
        })
        .join("")}
      <p class="muted small" style="margin:4px 0 0">
        Completed: <strong>${wf.dropped_off}</strong> / ${wf.total} drop-offs · Avg distance <strong>${wf.avg_distance_km} km</strong>
      </p>
    </div>
  `;
}

import { api, esc, showToast } from "./api.js";
import { renderEwasteChart, renderLineForecastChart } from "./charts.js";
import { initLiquidGlassFX } from "./glass-fx.js";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const state = {
  analysis: null,
  recommendations: [],
  scores: [],
  food: [],
  ewaste: [],
  energy: [],
};

const MODULE_PILL = {
  FOODPRINT: "pill-food",
  "E-CYCLE": "pill-ewaste",
  WATTWISE: "pill-energy",
};

function setDefaultDates() {
  const today = new Date().toISOString().slice(0, 10);
  $$('input[type="date"]').forEach((inp) => {
    if (!inp.value) inp.value = today;
  });
}

function switchTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
}

function setSampleBanner(hasSample) {
  $("#sampleBadge").classList.toggle("hidden", !hasSample);
  $("#sampleBanner").classList.toggle("hidden", !hasSample);
}

function renderRing(score) {
  const circ = 314.16;
  const ring = $("#overallRing");
  if (score == null) {
    ring.style.strokeDashoffset = circ;
    ring.style.stroke = "rgba(255,255,255,0.28)";
    return;
  }
  const pct = Math.max(0, Math.min(100, Number(score)));
  ring.style.strokeDashoffset = (circ * (1 - pct / 100)).toFixed(2);
  ring.style.stroke = pct >= 75 ? "#34d399" : pct >= 50 ? "#fbbf24" : "#fb7185";
}

function renderAnalysis(res) {
  state.analysis = res;
  const s = res.scores || {};
  $("#scoreOverall").textContent = s.overall != null ? s.overall : "—";
  $("#scoreFood").textContent = s.food != null ? s.food : "—";
  $("#scoreEwaste").textContent = s.ewaste != null ? s.ewaste : "—";
  $("#scoreEnergy").textContent = s.energy != null ? s.energy : "—";
  renderRing(s.overall);
  $("#crossDomainNote").textContent = res.cross_domain_note || "";

  const F = res.food;
  if (F) {
    $("#foodHeadline").textContent = `${F.wasted_kg} kg wasted of ${F.prepared_kg} kg (${F.waste_ratio_pct}%)`;
    const fTotal = (F.forecast_7d_kg || []).reduce((a, b) => a + b, 0);
    $("#foodForecastBadge").textContent = `7d forecast: ${fTotal.toFixed(1)} kg`;
    renderLineForecastChart("#chartFood", F.daily, F.forecast_7d_kg, {
      valueKey: "wasted_kg",
      unit: "kg",
      color: "var(--chart-accent)",
      forecastColor: "var(--chart-line-forecast)",
      label: "Food waste trend",
    });
  } else {
    $("#foodHeadline").textContent = "No food records yet";
    $("#foodForecastBadge").textContent = "Forecast: —";
    renderLineForecastChart("#chartFood", [], [], {});
  }

  const E = res.ewaste;
  if (E) {
    $("#ewasteHeadline").textContent = `${E.recovered} of ${E.total} devices recovered`;
    const pct = E.total ? Math.round((E.recovered / E.total) * 100) : 0;
    $("#ewasteRecoveryBadge").textContent = `Recovered: ${pct}%`;
    renderEwasteChart(E);
  } else {
    $("#ewasteHeadline").textContent = "No e-waste records yet";
    $("#ewasteRecoveryBadge").textContent = "Recovered: —";
    renderEwasteChart(null);
  }

  const N = res.energy;
  if (N) {
    const sign = N.weekly_change_pct > 0 ? "+" : "";
    $("#energyHeadline").textContent = `Avg ${N.avg_kwh_per_day} kWh/day · ${sign}${N.weekly_change_pct}% wk`;
    const nTotal = (N.forecast_7d_kwh || []).reduce((a, b) => a + b, 0);
    $("#energyForecastBadge").textContent = `7d forecast: ${nTotal.toFixed(0)} kWh`;
    renderLineForecastChart("#chartEnergy", N.daily, N.forecast_7d_kwh, {
      valueKey: "kwh",
      unit: "kWh",
      color: "var(--chart-line-neutral)",
      forecastColor: "var(--chart-accent)",
      showAnomalyLegend: true,
      label: "Energy usage trend",
    });
  } else {
    $("#energyHeadline").textContent = "No energy records yet";
    $("#energyForecastBadge").textContent = "Forecast: —";
    renderLineForecastChart("#chartEnergy", [], [], {});
  }

  if (res.sample_info) setSampleBanner(res.sample_info.has_sample);
}

function renderRecommendations() {
  const modFilter = $("#recFilterModule").value;
  const statusFilter = $("#recFilterStatus").value;
  const filtered = state.recommendations.filter((r) => {
    const okMod = modFilter === "ALL" || r.module === modFilter;
    const okSt = statusFilter === "ALL" || r.status === statusFilter;
    return okMod && okSt;
  });

  const list = $("#recommendationsList");
  if (!filtered.length) {
    list.innerHTML = '<p class="muted">No recommendations match the current filter.</p>';
    return;
  }

  list.innerHTML = filtered
    .map(
      (r) => `
      <div class="rec-item">
        <div class="rec-body">
          <div class="rec-meta">
            <span class="pill ${MODULE_PILL[r.module] || "badge-neutral"}">${esc(r.module)}</span>
            <span class="badge badge-neutral">Priority ${esc(r.priority)}</span>
            <span class="badge badge-neutral">${esc(r.evidence_type)}</span>
          </div>
          <h3>${esc(r.title)}</h3>
          <p>${esc(r.explanation)}</p>
          <p class="muted small">${esc(r.evidence)}</p>
        </div>
        <div>
          <select class="rec-status-select" data-id="${r.id}" aria-label="Recommendation status">
            ${["Open", "In progress", "Done"]
              .map((st) => `<option value="${st}" ${r.status === st ? "selected" : ""}>${st}</option>`)
              .join("")}
          </select>
        </div>
      </div>
    `
    )
    .join("");
}

function renderScoresHistory() {
  const body = $("#scoresHistoryBody");
  if (!state.scores.length) {
    body.innerHTML = '<tr><td colspan="5" class="muted">No score snapshots yet.</td></tr>';
    return;
  }
  body.innerHTML = [...state.scores]
    .reverse()
    .slice(0, 15)
    .map(
      (s) => `
      <tr>
        <td>${esc(s.created_at)}</td>
        <td><strong>${esc(s.overall)}</strong></td>
        <td>${esc(s.food)}</td>
        <td>${esc(s.ewaste)}</td>
        <td>${esc(s.energy)}</td>
      </tr>
    `
    )
    .join("");
}

function sourceBadge(row) {
  return row.is_sample
    ? '<span class="badge badge-warn">SIMULATED</span>'
    : '<span class="badge badge-ok">LIVE</span>';
}

function renderTables() {
  $("#foodCountBadge").textContent = `${state.food.length} records`;
  $("#foodTableBody").innerHTML = state.food.length
    ? [...state.food]
        .reverse()
        .map(
          (r) => `
          <tr>
            <td>${esc(r.date)}</td>
            <td>${esc(r.prepared_kg)} kg</td>
            <td>${esc(r.consumed_kg)} kg</td>
            <td>${esc(r.wasted_kg)} kg</td>
            <td>${sourceBadge(r)}</td>
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/food/${r.id}">Delete</button></td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No food records logged yet.</td></tr>';

  $("#ewasteCountBadge").textContent = `${state.ewaste.length} records`;
  $("#ewasteTableBody").innerHTML = state.ewaste.length
    ? [...state.ewaste]
        .reverse()
        .map(
          (r) => `
          <tr>
            <td>${esc(r.date)}</td>
            <td>${esc(r.device_type)}</td>
            <td>${esc(r.quantity)}</td>
            <td>${esc(r.condition)}</td>
            <td><span class="pill pill-ewaste">${esc(r.pathway)}</span></td>
            <td>
              <select class="ew-status-select" data-id="${r.id}" aria-label="E-waste recovery status">
                <option value="Pending" ${r.status === "Pending" ? "selected" : ""}>Pending</option>
                <option value="Recovered" ${r.status === "Recovered" ? "selected" : ""}>Recovered</option>
              </select>
            </td>
            <td>${sourceBadge(r)}</td>
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/ewaste/${r.id}">Delete</button></td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="8" class="muted">No e-waste records logged yet.</td></tr>';

  $("#energyCountBadge").textContent = `${state.energy.length} records`;
  $("#energyTableBody").innerHTML = state.energy.length
    ? [...state.energy]
        .reverse()
        .map(
          (r) => `
          <tr>
            <td>${esc(r.date)}</td>
            <td>${esc(r.building)}</td>
            <td>${esc(r.kwh)} kWh</td>
            <td>${sourceBadge(r)}</td>
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/energy/${r.id}">Delete</button></td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="5" class="muted">No energy readings logged yet.</td></tr>';

  const anySample = [...state.food, ...state.ewaste, ...state.energy].some((r) => r.is_sample);
  setSampleBanner(anySample);
}

async function refreshAll(runAnalyse = false) {
  if (runAnalyse) {
    const res = await api("/api/analyse", { method: "POST" });
    const data = await api("/api/bootstrap");
    state.food = data.food;
    state.ewaste = data.ewaste;
    state.energy = data.energy;
    state.recommendations = data.recommendations;
    state.scores = data.scores;
    renderTables();
    renderRecommendations();
    renderScoresHistory();
    renderAnalysis(res);
    return;
  }

  const data = await api("/api/bootstrap");
  state.food = data.food;
  state.ewaste = data.ewaste;
  state.energy = data.energy;
  state.recommendations = data.recommendations;
  state.scores = data.scores;
  renderTables();
  renderRecommendations();
  renderScoresHistory();
  renderAnalysis(data.summary);
}

function wireEvents() {
  $$(".tab").forEach((btn) =>
    btn.addEventListener("click", () => switchTab(btn.dataset.tab))
  );

  $("#recFilterModule").addEventListener("change", renderRecommendations);
  $("#recFilterStatus").addEventListener("change", renderRecommendations);

  $("#btnSample").addEventListener("click", async () => {
    try {
      const res = await api("/api/sample", { method: "POST" });
      await refreshAll(true);
      showToast(res.note || "Sample data loaded and analysed.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#btnAnalyse").addEventListener("click", async () => {
    try {
      await refreshAll(true);
      showToast("Analysis updated.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#btnReset").addEventListener("click", async () => {
    if (!window.confirm("Clear all Food, E-Waste, Energy, Recommendations, and Score records?")) return;
    try {
      await api("/api/reset", { method: "POST" });
      await refreshAll(true);
      showToast("All records cleared.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formFood").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/food", {
        method: "POST",
        body: JSON.stringify({
          date: fd.get("date"),
          prepared_kg: Number(fd.get("prepared_kg")),
          consumed_kg: Number(fd.get("consumed_kg")),
          wasted_kg: Number(fd.get("wasted_kg")),
        }),
      });
      e.target.reset();
      setDefaultDates();
      await refreshAll(true);
      showToast("Food record added.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formEwaste").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/ewaste", {
        method: "POST",
        body: JSON.stringify({
          date: fd.get("date"),
          device_type: fd.get("device_type"),
          quantity: Number(fd.get("quantity")),
          condition: fd.get("condition"),
        }),
      });
      e.target.reset();
      setDefaultDates();
      await refreshAll(true);
      showToast(`E-waste logged (pathway: ${res.pathway}).`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formEnergy").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/energy", {
        method: "POST",
        body: JSON.stringify({
          date: fd.get("date"),
          building: fd.get("building"),
          kwh: Number(fd.get("kwh")),
        }),
      });
      e.target.reset();
      setDefaultDates();
      await refreshAll(true);
      showToast("Energy reading added.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.addEventListener("change", async (e) => {
    if (e.target.classList.contains("rec-status-select")) {
      const id = e.target.dataset.id;
      try {
        await api(`/api/recommendations/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        await refreshAll(false);
        showToast("Recommendation status updated.");
      } catch (err) {
        showToast(err.message, true);
      }
    } else if (e.target.classList.contains("ew-status-select")) {
      const id = e.target.dataset.id;
      try {
        await api(`/api/ewaste/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        await refreshAll(true);
        showToast("E-waste status updated.");
      } catch (err) {
        showToast(err.message, true);
      }
    }
  });

  document.addEventListener("click", async (e) => {
    if (!e.target.classList.contains("del-row")) return;
    const endpoint = e.target.dataset.endpoint;
    try {
      await api(endpoint, { method: "DELETE" });
      await refreshAll(true);
      showToast("Record deleted.");
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

setDefaultDates();
initLiquidGlassFX();
wireEvents();
refreshAll(false).catch((err) => showToast(err.message, true));

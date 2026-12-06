import { api, esc, showToast } from "./api.js";
import { renderEwasteChart, renderLineForecastChart, renderWasteFinderChart } from "./charts.js";
import { initLiquidGlassFX } from "./glass-fx.js";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const state = {
  analysis: null,
  recommendations: [],
  scores: [],
  food: [],
  ewaste: [],
  waste_finder: [],
  complaints: [],
  geo: null,
  cmpGeo: null,
  cmpMap: null,
  cmpMarker: null,
  lastSearch: null,
  wfMap: null,
  wfMarkers: [],
  selectedFacility: null,
  supervisorUnlocked: false,
};

const MODULE_PILL = {
  FOODPRINT: "pill-food",
  "E-CYCLE": "pill-ewaste",
  "WASTE FINDER": "pill-wastefinder",
};

function setDefaultDates() {
  const today = new Date().toISOString().slice(0, 10);
  $$('input[type="date"]').forEach((inp) => {
    if (!inp.value) inp.value = today;
  });
}

function switchTab(name) {
  document.documentElement.dataset.activeTab = name;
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

function animateCounter(el, target, decimals = 1) {
  if (target == null || !Number.isFinite(Number(target))) {
    el.textContent = "—";
    return;
  }
  const end = Number(target);
  const start = Number(el.dataset.val ?? 0) || 0;
  el.dataset.val = end;
  const dur = 550;
  const t0 = performance.now();
  function step(now) {
    const p = Math.min(1, (now - t0) / dur);
    const eased = 1 - Math.pow(1 - p, 3);
    const cur = start + (end - start) * eased;
    el.textContent = decimals === 0 ? Math.round(cur) : cur.toFixed(decimals);
    if (p < 1) requestAnimationFrame(step);
    else el.textContent = String(end);
  }
  requestAnimationFrame(step);
}

function renderAnalysis(res) {
  state.analysis = res;
  const s = res.scores || {};
  animateCounter($("#scoreOverall"), s.overall, 1);
  animateCounter($("#scoreFood"), s.food, 1);
  animateCounter($("#scoreEwaste"), s.ewaste, 1);
  animateCounter($("#scoreWasteFinder"), s.waste_finder, 1);
  renderRing(s.overall);
  $("#crossDomainNote").textContent = res.cross_domain_note || "";

  const F = res.food;
  if (F) {
    $("#foodHeadline").textContent = `${F.wasted_kg} kg wasted of ${F.prepared_kg} kg (${F.waste_ratio_pct}%)`;
    const fTotal = (F.forecast_7d_kg || []).reduce((a, b) => a + b, 0);
    $("#foodForecastBadge").textContent = `7d forecast: ${fTotal.toFixed(1)} kg`;
    $("#foodHeroPrepared").textContent = `${F.prepared_kg} kg`;
    $("#foodHeroWasted").textContent = `${F.wasted_kg} kg`;
    $("#foodHeroRatio").textContent = `${F.waste_ratio_pct}%`;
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
    $("#foodHeroPrepared").textContent = "0 kg";
    $("#foodHeroWasted").textContent = "0 kg";
    $("#foodHeroRatio").textContent = "0%";
    renderLineForecastChart("#chartFood", [], [], {});
  }

  const E = res.ewaste;
  if (E) {
    $("#ewasteHeadline").textContent = `${E.recovered} of ${E.total} devices recovered`;
    const pct = E.total ? Math.round((E.recovered / E.total) * 100) : 0;
    $("#ewasteRecoveryBadge").textContent = `Recovered: ${pct}%`;
    $("#ewHeroReuse").textContent = E.pathways?.Reuse ?? 0;
    $("#ewHeroRepair").textContent = E.pathways?.Repair ?? 0;
    $("#ewHeroRecycle").textContent = E.pathways?.Recycle ?? 0;
    renderEwasteChart(E);
  } else {
    $("#ewasteHeadline").textContent = "No e-waste records yet";
    $("#ewasteRecoveryBadge").textContent = "Recovered: —";
    $("#ewHeroReuse").textContent = "0";
    $("#ewHeroRepair").textContent = "0";
    $("#ewHeroRecycle").textContent = "0";
    renderEwasteChart(null);
  }

  const W = res.waste_finder;
  if (W) {
    $("#wasteFinderHeadline").textContent = `${W.dropped_off} of ${W.total} drop-offs completed`;
    $("#wasteFinderBadge").textContent = `Avg: ${W.avg_distance_km} km`;
    renderWasteFinderChart(W);
  } else {
    $("#wasteFinderHeadline").textContent = "No drop-offs logged yet";
    $("#wasteFinderBadge").textContent = "Avg: —";
    renderWasteFinderChart(null);
  }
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
        <td>${esc(s.waste_finder)}</td>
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
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/food/${r.id}">Delete</button></td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="5" class="muted">No food records logged yet.</td></tr>';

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
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/ewaste/${r.id}">Delete</button></td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="7" class="muted">No e-waste records logged yet.</td></tr>';

  $("#wfCountBadge").textContent = `${state.waste_finder.length} records`;
  $("#wfTableBody").innerHTML = state.waste_finder.length
    ? state.waste_finder
        .map(
          (r) => {
            const slotText = r.slot_date
              ? `${esc(r.slot_date)}${r.slot_time ? `<br><span class="muted small">${esc(r.slot_time)}</span>` : ""}`
              : esc(r.date);
            const weightDist = `${r.estimated_kg ? `${esc(r.estimated_kg)} kg · ` : ""}${esc(r.distance_km)} km`;
            return `
          <tr>
            <td>${slotText}</td>
            <td>${esc(r.item_query)}</td>
            <td><span class="pill pill-wastefinder">${esc(r.category)}</span></td>
            <td>${esc(r.facility_name)}</td>
            <td class="mono">${weightDist}</td>
            <td class="mono">${r.booking_code ? esc(r.booking_code) : "—"}</td>
            <td>
              <select class="wf-status-select" data-id="${r.id}" aria-label="Drop-off status">
                <option value="Booked" ${r.status === "Booked" ? "selected" : ""}>Booked</option>
                <option value="Planned" ${r.status === "Planned" ? "selected" : ""}>Planned</option>
                <option value="Dropped Off" ${r.status === "Dropped Off" ? "selected" : ""}>Dropped Off</option>
                <option value="Cancelled" ${r.status === "Cancelled" ? "selected" : ""}>Cancelled</option>
              </select>
            </td>
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/waste-finder/logs/${r.id}">Delete</button></td>
          </tr>`;
          }
        )
        .join("")
    : '<tr><td colspan="8" class="muted">No waste disposal slots booked yet.</td></tr>';

  const cmpBadge = $("#cmpCountBadge");
  const cmpBody = $("#cmpTableBody");
  if (cmpBadge && cmpBody) {
    cmpBadge.textContent = `${state.complaints.length} records`;
    cmpBody.innerHTML = state.complaints.length
      ? state.complaints
          .map(
            (r) => `
          <tr>
            <td class="mono">${esc(r.ref_code)}</td>
            <td>${r.photo_url ? `<a href="${esc(r.photo_url)}" target="_blank" rel="noopener"><img src="${esc(r.photo_url)}" class="cmp-thumb" alt="Issue photo"></a>` : '<span class="muted small">No photo</span>'}</td>
            <td><strong>${esc(r.category)}</strong><br><span class="muted small">${esc(r.authority)}</span><br><span class="muted small">${esc(r.description)}</span></td>
            <td>${esc(r.address || "GPS Only")}${r.lat != null && r.lon != null ? `<br><a class="muted small" href="https://www.google.com/maps?q=${r.lat},${r.lon}" target="_blank" rel="noopener">${Number(r.lat).toFixed(4)}, ${Number(r.lon).toFixed(4)}</a>` : ""}</td>
            <td>
              <select class="cmp-status-select" data-id="${r.id}">
                <option value="Filed" ${r.status === "Filed" ? "selected" : ""}>Filed</option>
                <option value="Submitted to Portal" ${r.status === "Submitted to Portal" ? "selected" : ""}>Submitted to Portal</option>
                <option value="In Progress" ${r.status === "In Progress" ? "selected" : ""}>In Progress</option>
                <option value="Resolved" ${r.status === "Resolved" ? "selected" : ""}>Resolved</option>
              </select>
            </td>
            <td><button class="glass-btn glass-btn-danger glass-btn-xs del-row" data-endpoint="/api/complaints/${r.id}">Delete</button></td>
          </tr>`
          )
          .join("")
      : '<tr><td colspan="6" class="muted">No complaints filed yet.</td></tr>';
  }
}

function renderActiveUser(user) {
  const nameEl = $("#activeUserName");
  const logoutRow = $("#userLogoutRow");
  const emailText = $("#signedInEmailText");
  if (user && user.email) {
    nameEl.textContent = `${user.name} (${user.email})`;
    if (logoutRow) logoutRow.classList.remove("hidden");
    if (emailText) emailText.textContent = user.email;
  } else {
    nameEl.textContent = user?.name && user.name !== "Guest User" ? user.name : "Sign in with Gmail";
    if (logoutRow) logoutRow.classList.add("hidden");
  }
}

async function refreshAll(runAnalyse = false) {
  if (runAnalyse) {
    const res = await api("/api/analyse", { method: "POST" });
    const data = await api("/api/bootstrap");
    renderActiveUser(data.user);
    state.food = data.food;
    state.ewaste = data.ewaste;
    state.waste_finder = data.waste_finder;
    state.complaints = data.complaints || [];
    state.recommendations = data.recommendations;
    state.scores = data.scores;
    renderTables();
    renderRecommendations();
    renderScoresHistory();
    renderAnalysis(res);
    return;
  }

  const data = await api("/api/bootstrap");
  renderActiveUser(data.user);
  state.food = data.food;
  state.ewaste = data.ewaste;
  state.waste_finder = data.waste_finder;
  state.complaints = data.complaints || [];
  state.recommendations = data.recommendations;
  state.scores = data.scores;
  renderTables();
  renderRecommendations();
  renderScoresHistory();
  renderAnalysis(data.summary);
  if (data.supervisor?.authenticated) {
    loadSupervisorData().catch(() => {});
  }
}

async function loadSupervisorData() {
  const data = await api("/api/supervisor/data");
  state.supervisorUnlocked = true;
  $("#supervisorLoginCard").classList.add("hidden");
  $("#supervisorDashboard").classList.remove("hidden");
  $("#supTotalUsers").textContent = data.totals.users;
  $("#supTotalFood").textContent = data.totals.food;
  $("#supTotalEwaste").textContent = data.totals.ewaste;
  $("#supTotalBookings").textContent = data.totals.waste_finder;
  $("#supUsersBadge").textContent = `${data.users.length} users`;

  $("#supUsersTableBody").innerHTML = data.users.length
    ? data.users
        .map(
          (u) => `
          <tr>
            <td><strong>${esc(u.name)}</strong>${u.email ? `<br><span class="muted small">${esc(u.email)}</span>` : ""}</td>
            <td>${esc(u.organization)}</td>
            <td class="mono">${u.counts.food}</td>
            <td class="mono">${u.counts.ewaste}</td>
            <td class="mono">${u.counts.waste_finder}</td>
            <td class="mono">${u.scores.overall != null ? u.scores.overall : "—"}</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No users registered yet.</td></tr>';

  $("#supWfBadge").textContent = `${data.waste_finder.length} records`;
  $("#supWfTableBody").innerHTML = data.waste_finder.length
    ? data.waste_finder
        .map(
          (r) => `
          <tr>
            <td><strong>${esc(r.user_name)}</strong><br><span class="muted small">${esc(r.organization)}</span></td>
            <td>${esc(r.slot_date || r.date)}${r.slot_time ? `<br><span class="muted small">${esc(r.slot_time)}</span>` : ""}</td>
            <td>${esc(r.item_query)}</td>
            <td>${esc(r.facility_name)}</td>
            <td class="mono">${r.estimated_kg ? `${esc(r.estimated_kg)} kg · ` : ""}${esc(r.distance_km)} km</td>
            <td class="mono">${esc(r.booking_code || "—")}</td>
            <td>
              <select class="wf-status-select" data-id="${r.id}">
                <option value="Booked" ${r.status === "Booked" ? "selected" : ""}>Booked</option>
                <option value="Planned" ${r.status === "Planned" ? "selected" : ""}>Planned</option>
                <option value="Dropped Off" ${r.status === "Dropped Off" ? "selected" : ""}>Dropped Off</option>
                <option value="Cancelled" ${r.status === "Cancelled" ? "selected" : ""}>Cancelled</option>
              </select>
            </td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="7" class="muted">No disposal bookings across users yet.</td></tr>';

  $("#supFoodBadge").textContent = `${data.food.length} records`;
  $("#supFoodTableBody").innerHTML = data.food.length
    ? data.food
        .map(
          (r) => `
          <tr>
            <td>${esc(r.user_name)}</td>
            <td>${esc(r.date)}</td>
            <td>${esc(r.prepared_kg)} kg</td>
            <td>${esc(r.consumed_kg)} kg</td>
            <td>${esc(r.wasted_kg)} kg</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="5" class="muted">No food records across users yet.</td></tr>';

  $("#supEwasteBadge").textContent = `${data.ewaste.length} records`;
  $("#supEwasteTableBody").innerHTML = data.ewaste.length
    ? data.ewaste
        .map(
          (r) => `
          <tr>
            <td>${esc(r.user_name)}</td>
            <td>${esc(r.date)}</td>
            <td>${esc(r.device_type)}</td>
            <td>${esc(r.quantity)}</td>
            <td>${esc(r.condition)}</td>
            <td>${esc(r.status)}</td>
          </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No e-waste records across users yet.</td></tr>';

  const supCmpBadge = $("#supCmpBadge");
  const supCmpBody = $("#supCmpTableBody");
  if (supCmpBadge && supCmpBody) {
    const cmps = data.complaints || [];
    supCmpBadge.textContent = `${cmps.length} records`;
    supCmpBody.innerHTML = cmps.length
      ? cmps
          .map(
            (r) => `
          <tr>
            <td><strong>${esc(r.user_name)}</strong><br><span class="muted small">${esc(r.organization)}</span></td>
            <td class="mono">${esc(r.ref_code)}</td>
            <td>${r.photo_url ? `<a href="${esc(r.photo_url)}" target="_blank" rel="noopener"><img src="${esc(r.photo_url)}" class="cmp-thumb" alt="Issue photo"></a>` : "—"}</td>
            <td><strong>${esc(r.category)}</strong><br><span class="muted small">${esc(r.authority)}</span></td>
            <td>${esc(r.address || "GPS")}${r.lat != null && r.lon != null ? `<br><a class="muted small" href="https://www.google.com/maps?q=${r.lat},${r.lon}" target="_blank" rel="noopener">${Number(r.lat).toFixed(4)}, ${Number(r.lon).toFixed(4)}</a>` : ""}</td>
            <td>
              <select class="cmp-status-select" data-id="${r.id}">
                <option value="Filed" ${r.status === "Filed" ? "selected" : ""}>Filed</option>
                <option value="Submitted to Portal" ${r.status === "Submitted to Portal" ? "selected" : ""}>Submitted to Portal</option>
                <option value="In Progress" ${r.status === "In Progress" ? "selected" : ""}>In Progress</option>
                <option value="Resolved" ${r.status === "Resolved" ? "selected" : ""}>Resolved</option>
              </select>
            </td>
          </tr>`
          )
          .join("")
      : '<tr><td colspan="6" class="muted">No civic complaints across users yet.</td></tr>';
  }
}

function renderWasteMap(center, facilities) {
  const mapEl = $("#wfMap");
  if (!mapEl || typeof window.L === "undefined" || !center || center.lat == null || center.lon == null) return;
  mapEl.classList.remove("hidden");

  if (!state.wfMap) {
    state.wfMap = window.L.map(mapEl).setView([center.lat, center.lon], 13);
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(state.wfMap);
  } else {
    state.wfMap.setView([center.lat, center.lon], 13);
  }

  state.wfMarkers.forEach((m) => state.wfMap.removeLayer(m));
  state.wfMarkers = [];

  const userMarker = window.L.circleMarker([center.lat, center.lon], {
    radius: 9,
    color: "#34d399",
    fillColor: "#10b981",
    fillOpacity: 0.9,
    weight: 3,
  })
    .addTo(state.wfMap)
    .bindPopup(`<strong>Your Location</strong><br>${esc(center.label || "Search Center")}`);
  state.wfMarkers.push(userMarker);

  const bounds = [[center.lat, center.lon]];
  (facilities || []).forEach((f, idx) => {
    if (f.lat == null || f.lon == null) return;
    bounds.push([f.lat, f.lon]);
    const marker = window.L.marker([f.lat, f.lon]).addTo(state.wfMap);
    marker.bindPopup(
      `<strong>${esc(f.name)}</strong><br>${esc(f.distance_km)} km · ${esc(f.opening_hours)}<br>` +
        `<button type="button" class="wf-popup-book" data-idx="${idx}" style="margin-top:6px;padding:4px 10px;border-radius:6px;border:0;background:#10b981;color:#fff;cursor:pointer;">Book Slot</button>`
    );
    state.wfMarkers.push(marker);
  });

  if (bounds.length > 1) {
    state.wfMap.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
  }
  setTimeout(() => state.wfMap && state.wfMap.invalidateSize(), 120);
}

function openBookingCard(idx) {
  if (!state.lastSearch || !state.lastSearch.facilities[idx]) return;
  const f = state.lastSearch.facilities[idx];
  state.selectedFacility = f;
  $("#wfBookFacilityLabel").textContent = `${f.name} · ${f.distance_km} km (${f.opening_hours})`;
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  if (!$("#wfBookDate").value) $("#wfBookDate").value = tomorrow;
  $("#wfBookingCard").classList.remove("hidden");
  $("#wfBookingCard").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function wireEvents() {
  $$(".tab").forEach((btn) =>
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
      if (btn.dataset.tab === "wastefinder" && state.wfMap) {
        setTimeout(() => state.wfMap.invalidateSize(), 120);
      }
    })
  );

  $("#recFilterModule").addEventListener("change", renderRecommendations);
  $("#recFilterStatus").addEventListener("change", renderRecommendations);

  $("#btnUserProfile").addEventListener("click", () => {
    $("#userModal").classList.remove("hidden");
  });

  $("#btnCloseUserModal").addEventListener("click", () => {
    $("#userModal").classList.add("hidden");
  });

  $$(".auth-mode-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".auth-mode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const mode = btn.dataset.mode;
      $("#formUserLogin").classList.toggle("hidden", mode !== "login");
      $("#formUserRegister").classList.toggle("hidden", mode !== "register");
      $("#formUserReset").classList.toggle("hidden", mode !== "reset");
    })
  );

  $("#formUserLogin").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const user = await api("/api/users/login", {
        method: "POST",
        body: JSON.stringify({
          email: String(fd.get("email") || "").trim(),
          password: String(fd.get("password") || ""),
        }),
      });
      $("#userModal").classList.add("hidden");
      e.target.reset();
      await refreshAll(false);
      showToast(`Signed in as ${user.name} (${user.email}).`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formUserRegister").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const user = await api("/api/users/register", {
        method: "POST",
        body: JSON.stringify({
          name: String(fd.get("name") || "").trim(),
          email: String(fd.get("email") || "").trim(),
          organization: String(fd.get("organization") || "").trim(),
          password: String(fd.get("password") || ""),
        }),
      });
      $("#userModal").classList.add("hidden");
      e.target.reset();
      await refreshAll(false);
      showToast(`Account created! Signed in as ${user.name} (${user.email}).`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formUserReset").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/users/reset-password", {
        method: "POST",
        body: JSON.stringify({
          email: String(fd.get("email") || "").trim(),
          new_password: String(fd.get("new_password") || ""),
        }),
      });
      e.target.reset();
      showToast(res.message || "Password reset successfully.");
      document.querySelector('.auth-mode-btn[data-mode="login"]').click();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#btnUserLogout").addEventListener("click", async () => {
    await api("/api/users/logout", { method: "POST" });
    $("#userModal").classList.add("hidden");
    await refreshAll(false);
    showToast("Signed out.");
  });

  $$(".sup-mode-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".sup-mode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const mode = btn.dataset.mode;
      $("#formSupervisorLogin").classList.toggle("hidden", mode !== "login");
      $("#formSupervisorReset").classList.toggle("hidden", mode !== "reset");
    })
  );

  $("#formSupervisorLogin").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = $("#supervisorEmailInput").value.trim();
    const pw = $("#supervisorPasswordInput").value;
    try {
      await api("/api/supervisor/login", {
        method: "POST",
        body: JSON.stringify({ email, password: pw }),
      });
      $("#supervisorPasswordInput").value = "";
      await loadSupervisorData();
      showToast("Supervisor panel unlocked.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#formSupervisorReset").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const cred = String(fd.get("credential") || "");
    try {
      const res = await api("/api/supervisor/reset-password", {
        method: "POST",
        body: JSON.stringify({
          email: String(fd.get("email") || "").trim(),
          current_password: cred,
          recovery_key: cred,
          new_password: String(fd.get("new_password") || ""),
        }),
      });
      e.target.reset();
      showToast(res.message || "Supervisor password updated.");
      document.querySelector('.sup-mode-btn[data-mode="login"]').click();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("#btnSupervisorRefresh").addEventListener("click", () => {
    loadSupervisorData().then(() => showToast("Supervisor view refreshed.")).catch((err) => showToast(err.message, true));
  });

  $("#btnSupervisorLogout").addEventListener("click", async () => {
    await api("/api/supervisor/logout", { method: "POST" });
    state.supervisorUnlocked = false;
    $("#supervisorDashboard").classList.add("hidden");
    $("#supervisorLoginCard").classList.remove("hidden");
    showToast("Supervisor panel locked.");
  });

  $("#btnOpenSupervisor").addEventListener("click", () => {
    if (window.innerWidth <= 768) {
      showToast("Supervisor access is available on laptop/desktop only.", true);
      return;
    }
    switchTab("supervisor");
    if (state.supervisorUnlocked) {
      loadSupervisorData().catch(() => {});
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  setInterval(() => {
    if (state.supervisorUnlocked && $("#tab-supervisor")?.classList.contains("active")) {
      loadSupervisorData().catch(() => {});
    }
  }, 8000);

  $("#btnAnalyse").addEventListener("click", async () => {
    try {
      await refreshAll(true);
      showToast("Analysis updated.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  function updateFoodLiveBalance() {
    const p = Number($("#foodPrepInput")?.value || 0);
    const c = Number($("#foodConsInput")?.value || 0);
    const w = Number($("#foodWasteInput")?.value || 0);
    const box = $("#foodLiveBalance");
    if (!box) return;
    if (!p) {
      box.textContent = "Enter prepared, consumed, and wasted kg to preview waste %.";
      return;
    }
    if (c + w > p * 1.001) {
      box.textContent = `Invalid: consumed + wasted (${(c + w).toFixed(1)} kg) exceeds prepared (${p.toFixed(1)} kg).`;
      return;
    }
    const pct = ((w / p) * 100).toFixed(1);
    const unserved = Math.max(0, p - c - w).toFixed(1);
    box.textContent = `Live preview: ${pct}% waste · ${unserved} kg surplus/unaccounted.`;
  }

  ["#foodPrepInput", "#foodConsInput", "#foodWasteInput"].forEach((sel) => {
    const el = $(sel);
    if (el) el.addEventListener("input", updateFoodLiveBalance);
  });

  $$(".food-preset-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      $("#foodPrepInput").value = btn.dataset.prep;
      $("#foodConsInput").value = btn.dataset.cons;
      $("#foodWasteInput").value = btn.dataset.waste;
      updateFoodLiveBalance();
    })
  );

  $$(".pathway-pick-card").forEach((btn) =>
    btn.addEventListener("click", () => {
      $$(".pathway-pick-card").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      $("#ewasteConditionSelect").value = btn.dataset.condition;
    })
  );

  $$(".wf-quick-chip").forEach((btn) =>
    btn.addEventListener("click", () => {
      $("#wfQueryInput").value = btn.dataset.query;
      if ($("#wfLocationInput").value.trim() || state.geo) {
        $("#formWasteFinder").requestSubmit();
      } else {
        $("#wfLocationInput").focus();
        showToast(`Selected "${btn.dataset.query}". Enter your city or click Use My GPS Location.`);
      }
    })
  );

  const ewPreset = $("#ewastePresetSelect");
  if (ewPreset) {
    ewPreset.addEventListener("change", () => {
      if (ewPreset.value) $("#ewasteDeviceInput").value = ewPreset.value;
    });
  }

  const wfPreset = $("#wfPresetSelect");
  if (wfPreset) {
    wfPreset.addEventListener("change", () => {
      if (wfPreset.value) $("#wfQueryInput").value = wfPreset.value;
    });
  }

  const cmpPhotoInput = $("#cmpPhotoInput");
  if (cmpPhotoInput) {
    cmpPhotoInput.addEventListener("change", () => {
      const file = cmpPhotoInput.files?.[0];
      const wrap = $("#cmpPhotoPreviewWrap");
      const img = $("#cmpPhotoPreview");
      if (file && wrap && img) {
        img.src = URL.createObjectURL(file);
        wrap.classList.remove("hidden");
      } else if (wrap) {
        wrap.classList.add("hidden");
      }
    });
  }

  function getRobustPosition() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Geolocation is not supported by this browser."));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        resolve,
        (err) => {
          if (err.code === 1) {
            reject(new Error("Location permission denied. Allow location access in browser settings or use 'Pin Address on Map'."));
            return;
          }
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: false,
            timeout: 12000,
            maximumAge: 300000,
          });
        },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
      );
    });
  }

  async function setComplaintPin(lat, lon, autoReverse = true) {
    state.cmpGeo = { lat, lon };
    $("#cmpGpsStatus").textContent = `GPS locked: ${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    const mapEl = $("#cmpMap");
    if (mapEl && typeof window.L !== "undefined") {
      mapEl.classList.remove("hidden");
      if (!state.cmpMap) {
        state.cmpMap = window.L.map(mapEl).setView([lat, lon], 15);
        window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution: "&copy; OpenStreetMap contributors",
          maxZoom: 19,
        }).addTo(state.cmpMap);
        state.cmpMap.on("click", (ev) => {
          setComplaintPin(ev.latlng.lat, ev.latlng.lng, true);
        });
      } else {
        state.cmpMap.setView([lat, lon], 15);
      }
      if (state.cmpMarker) state.cmpMap.removeLayer(state.cmpMarker);
      state.cmpMarker = window.L.marker([lat, lon])
        .addTo(state.cmpMap)
        .bindPopup("Complaint GPS Location (click map to adjust)")
        .openPopup();
      setTimeout(() => state.cmpMap && state.cmpMap.invalidateSize(), 120);
    }
    if (autoReverse) {
      try {
        const rev = await api(`/api/complaints/reverse-geocode?lat=${lat}&lon=${lon}`);
        if (rev.address) $("#cmpAddressInput").value = rev.address;
      } catch {}
    }
  }

  const btnCmpGps = $("#btnCmpGps");
  if (btnCmpGps) {
    btnCmpGps.addEventListener("click", async () => {
      $("#cmpGpsStatus").textContent = "Capturing GPS...";
      try {
        const pos = await getRobustPosition();
        await setComplaintPin(pos.coords.latitude, pos.coords.longitude, true);
        showToast("GPS location locked!");
      } catch (err) {
        $("#cmpGpsStatus").textContent = "GPS unavailable — enter address & click Pin Address on Map";
        showToast(err.message, true);
      }
    });
  }

  const btnCmpPinAddress = $("#btnCmpPinAddress");
  if (btnCmpPinAddress) {
    btnCmpPinAddress.addEventListener("click", async () => {
      const q = $("#cmpAddressInput")?.value.trim();
      if (!q) {
        showToast("Enter a ward, street, or city first, then click Pin Address on Map.", true);
        $("#cmpAddressInput")?.focus();
        return;
      }
      $("#cmpGpsStatus").textContent = "Pinning address...";
      try {
        const res = await api(`/api/complaints/geocode?q=${encodeURIComponent(q)}`);
        await setComplaintPin(res.lat, res.lon, false);
        $("#cmpAddressInput").value = res.address;
        showToast("Address pinned on map! Click anywhere on the map to fine-tune.");
      } catch (err) {
        $("#cmpGpsStatus").textContent = "";
        showToast(err.message, true);
      }
    });
  }

  const formCmp = $("#formComplaint");
  if (formCmp) {
    formCmp.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      if (state.cmpGeo) {
        fd.set("lat", String(state.cmpGeo.lat));
        fd.set("lon", String(state.cmpGeo.lon));
      }
      try {
        const resp = await fetch("/api/complaints", { method: "POST", body: fd });
        const res = await resp.json();
        if (!resp.ok) throw new Error(res.error || "Failed to submit complaint");
        e.target.reset();
        $("#cmpPhotoPreviewWrap")?.classList.add("hidden");
        $("#cmpHandoffCard")?.classList.remove("hidden");
        $("#cmpHandoffRef").textContent = `Reference ID: ${res.ref_code}`;
        $("#cmpGrievancePreview").textContent = res.grievance_text;
        await refreshAll(false);
        showToast(`Complaint ${res.ref_code} logged! Ready for BBMP / Govt. of India filing.`);
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  const btnCopyGrievance = $("#btnCopyGrievance");
  if (btnCopyGrievance) {
    btnCopyGrievance.addEventListener("click", async () => {
      const txt = $("#cmpGrievancePreview")?.textContent || "";
      if (!txt) return;
      try {
        await navigator.clipboard.writeText(txt);
        showToast("Grievance text copied! Paste into BBMP Sahaaya or CPGRAMS.");
      } catch {
        showToast("Could not copy automatically — select and copy the text above.", true);
      }
    });
  }

  $("#btnReset").addEventListener("click", async () => {
    if (!window.confirm("Clear all Food, E-Cycle, Waste Finder, Recommendations, and Score records?")) return;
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

  $("#btnUseLocation").addEventListener("click", async () => {
    $("#wfGeoStatus").textContent = "Locating...";
    try {
      const pos = await getRobustPosition();
      state.geo = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      $("#wfGeoStatus").textContent = `GPS: ${state.geo.lat.toFixed(3)}, ${state.geo.lon.toFixed(3)}`;
      showToast("GPS coordinates ready.");
    } catch (err) {
      $("#wfGeoStatus").textContent = "";
      showToast(err.message, true);
    }
  });

  $("#formWasteFinder").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const query = String(fd.get("query") || "").trim();
    const location = String(fd.get("location") || "").trim();
    const radius_km = Number(fd.get("radius_km") || 10);
    const list = $("#wfFacilitiesList");
    const clsBox = $("#wfClassificationBox");
    list.innerHTML = '<p class="muted small">Classifying waste item and querying OpenStreetMap facilities...</p>';

    try {
      const payload = { query, location, radius_km };
      if (!location && state.geo) {
        payload.lat = state.geo.lat;
        payload.lon = state.geo.lon;
      }
      const res = await api("/api/waste-finder/search", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      state.lastSearch = res;
      const c = res.classification;
      clsBox.classList.remove("hidden");
      clsBox.innerHTML = `
        <div class="rec-meta" style="margin-bottom:4px">
          <span class="pill pill-accent">${esc(c.ai_provider || "AI")} Category: ${esc(c.category)}</span>
          <span class="badge">${esc(c.pathway)}</span>
          <span class="badge">Hazard: ${esc(c.hazard_level)}</span>
        </div>
        <p style="margin:4px 0 0">${esc(c.handling_tip)}</p>
      `;
      $("#wfSearchSubtitle").textContent = `Showing centers near ${res.center?.label || "your location"}`;
      renderWasteMap(res.center, res.facilities);

      const warnHtml = res.api_warning ? `<p class="muted small" style="margin-bottom:8px">${esc(res.api_warning)}</p>` : "";
      if (!res.facilities || !res.facilities.length) {
        list.innerHTML = warnHtml + '<p class="muted small">No recycling centers found within this radius. Try increasing the radius to 25 km.</p>';
        return;
      }

      list.innerHTML =
        warnHtml +
        res.facilities
          .map(
            (f, idx) => `
          <div class="rec-item">
            <div class="rec-body">
              <div class="rec-meta">
                ${f.exact_match ? '<span class="pill pill-accent">Best Match</span>' : '<span class="badge">' + esc(f.amenity) + "</span>"}
                <span class="badge mono">${esc(f.distance_km)} km</span>
                <span class="badge">${esc(f.opening_hours)}</span>
              </div>
              <h3>${esc(f.name)}</h3>
              <p class="muted small">${esc(f.address)}</p>
              ${f.accepted?.length ? `<p class="muted small">Accepts: ${esc(f.accepted.join(", "))}</p>` : ""}
            </div>
            <div class="wf-actions-col">
              <button class="glass-btn glass-btn-xs wf-locate-btn" data-idx="${idx}" type="button">Locate</button>
              <a class="glass-btn glass-btn-xs" href="${esc(f.maps_url)}" target="_blank" rel="noopener noreferrer">Directions</a>
              <button class="glass-btn glass-btn-primary glass-btn-xs wf-book-btn" data-idx="${idx}" type="button">Book Slot</button>
            </div>
          </div>`
          )
          .join("");
    } catch (err) {
      list.innerHTML = `<p class="muted small">${esc(err.message)}</p>`;
      showToast(err.message, true);
    }
  });

  $("#btnCancelBooking").addEventListener("click", () => {
    $("#wfBookingCard").classList.add("hidden");
    state.selectedFacility = null;
  });

  $("#formBookSlot").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedFacility || !state.lastSearch) return;
    const f = state.selectedFacility;
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/waste-finder/logs", {
        method: "POST",
        body: JSON.stringify({
          item_query: state.lastSearch.classification.query,
          category: state.lastSearch.classification.category,
          location_label: state.lastSearch.center?.label || "Local Area",
          facility_name: f.name,
          distance_km: f.distance_km,
          slot_date: fd.get("slot_date"),
          slot_time: fd.get("slot_time"),
          estimated_kg: Number(fd.get("estimated_kg") || 1),
          notes: String(fd.get("notes") || "").trim(),
          facility_lat: f.lat,
          facility_lon: f.lon,
          status: "Booked",
        }),
      });
      $("#wfBookingCard").classList.add("hidden");
      state.selectedFacility = null;
      e.target.reset();
      await refreshAll(true);
      showToast(`Slot booked at ${f.name}! Code: ${res.booking_code}`);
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
    } else if (e.target.classList.contains("wf-status-select")) {
      const id = e.target.dataset.id;
      try {
        await api(`/api/waste-finder/logs/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        await refreshAll(true);
        showToast("Drop-off status updated.");
      } catch (err) {
        showToast(err.message, true);
      }
    } else if (e.target.classList.contains("cmp-status-select")) {
      const id = e.target.dataset.id;
      try {
        await api(`/api/complaints/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        await refreshAll(false);
        if (state.supervisorUnlocked) loadSupervisorData().catch(() => {});
        showToast("Complaint status updated.");
      } catch (err) {
        showToast(err.message, true);
      }
    }
  });

  document.addEventListener("click", async (e) => {
    if (e.target.classList.contains("wf-locate-btn") && state.lastSearch) {
      const idx = Number(e.target.dataset.idx);
      const f = state.lastSearch.facilities[idx];
      if (f && state.wfMap && f.lat != null && f.lon != null) {
        state.wfMap.setView([f.lat, f.lon], 15, { animate: true });
        const marker = state.wfMarkers[idx + 1];
        if (marker) marker.openPopup();
        $("#wfMap").scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      return;
    }
    if (e.target.classList.contains("wf-book-btn") || e.target.classList.contains("wf-popup-book")) {
      openBookingCard(Number(e.target.dataset.idx));
      return;
    }
    if (e.target.classList.contains("wf-log-btn") && state.lastSearch) {
      const f = state.lastSearch.facilities[Number(e.target.dataset.idx)];
      if (!f) return;
      try {
        await api("/api/waste-finder/logs", {
          method: "POST",
          body: JSON.stringify({
            item_query: state.lastSearch.classification.query,
            category: state.lastSearch.classification.category,
            location_label: state.lastSearch.center?.label || "Local Area",
            facility_name: f.name,
            distance_km: f.distance_km,
            status: "Planned",
          }),
        });
        await refreshAll(true);
        showToast(`Logged drop-off at ${f.name}.`);
      } catch (err) {
        showToast(err.message, true);
      }
      return;
    }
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

function initScrollReveal() {
  const els = $$(".reveal-on-scroll");
  if (!("IntersectionObserver" in window)) {
    els.forEach((el) => el.classList.add("is-visible"));
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08 }
  );
  els.forEach((el) => io.observe(el));
}

function initPWA() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  let deferredPrompt = null;
  const installBtn = $("#btnInstallApp");
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    if (installBtn) installBtn.classList.remove("hidden");
  });
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
      installBtn.classList.add("hidden");
    });
  }
}

function initWordReveals() {
  const targets = $$(".hero-lead, .category-hero-title, .card-head h2");
  targets.forEach((el) => {
    if (el.dataset.wordsWrapped) return;
    el.dataset.wordsWrapped = "1";
    const nodes = Array.from(el.childNodes);
    let idx = 0;
    const frag = document.createDocumentFragment();
    nodes.forEach((node) => {
      if (node.nodeType === Node.TEXT_NODE) {
        const parts = node.textContent.split(/(\s+)/);
        parts.forEach((part) => {
          if (!part) return;
          if (/^\s+$/.test(part)) {
            frag.appendChild(document.createTextNode(part));
          } else {
            const span = document.createElement("span");
            span.className = "word-reveal";
            span.style.setProperty("--word-i", idx++);
            span.textContent = part;
            frag.appendChild(span);
          }
        });
      } else {
        frag.appendChild(node.cloneNode(true));
      }
    });
    el.textContent = "";
    el.appendChild(frag);
  });

  const revealWords = (root) => {
    root.querySelectorAll(".word-reveal").forEach((w) => w.classList.add("in-view"));
  };

  if (!("IntersectionObserver" in window)) {
    targets.forEach(revealWords);
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          revealWords(entry.target);
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.05 }
  );
  targets.forEach((t) => io.observe(t));
}

function initCardStagger() {
  const cards = $$(".module-card, .creator-chip, .charts-editorial .card, .editorial-split .card");
  cards.forEach((c, i) => {
    c.classList.add("anim-card");
    c.style.setProperty("--stagger-i", i % 6);
  });
  if (!("IntersectionObserver" in window)) {
    cards.forEach((c) => c.classList.add("in-view"));
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in-view");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.06 }
  );
  cards.forEach((c) => io.observe(c));
}

function initScrollChoreography() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  let ticking = false;
  const root = document.documentElement;
  function update() {
    ticking = false;
    const y = window.scrollY || 0;
    const progress = Math.min(1, y / 420);
    root.style.setProperty("--hero-type-y", `${(-progress * 18).toFixed(1)}px`);
    root.style.setProperty("--hero-type-scale", (1 - progress * 0.035).toFixed(4));
    root.style.setProperty("--hero-type-alpha", (1 - progress * 0.35).toFixed(3));
    root.style.setProperty("--hero-left-x", `${(-progress * 28).toFixed(1)}%`);
    root.style.setProperty("--hero-right-x", `${(progress * 28).toFixed(1)}%`);
    root.style.setProperty("--hero-title-scale", (1 + progress * 0.025).toFixed(4));
    root.style.setProperty("--hero-title-spacing", `${(-0.02 - progress * 0.012).toFixed(4)}em`);
    root.style.setProperty("--hero-title-opacity", (1 - progress * 0.25).toFixed(3));
    root.style.setProperty("--hero-background-scale", (1.06 - progress * 0.04).toFixed(4));
    root.style.setProperty("--scroll-parallax-y", `${(-Math.min(y * 0.06, 36)).toFixed(1)}px`);
  }
  window.addEventListener(
    "scroll",
    () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(update);
      }
    },
    { passive: true }
  );
  update();
}

function initPresentationCardDeck() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  $$(".creator-chip").forEach((card, idx) => {
    let startX = 0;
    let dragging = false;
    const baseRot = (idx % 2 === 0 ? -0.6 : 0.6);
    card.style.transform = `rotate(${baseRot}deg)`;
    card.addEventListener("pointerdown", (e) => {
      dragging = true;
      startX = e.clientX;
      card.setPointerCapture(e.pointerId);
    });
    card.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const dx = Math.max(-48, Math.min(48, e.clientX - startX));
      card.style.transform = `translate3d(${dx}px, -4px, 0) rotate(${(baseRot + dx * 0.14).toFixed(2)}deg)`;
    });
    const release = () => {
      if (!dragging) return;
      dragging = false;
      card.style.transform = `rotate(${baseRot}deg)`;
    };
    card.addEventListener("pointerup", release);
    card.addEventListener("pointercancel", release);
  });
}

function initCursorFX() {
  if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const dot = document.createElement("div");
  dot.className = "cursor-dot";
  const ring = document.createElement("div");
  ring.className = "cursor-ring";
  document.body.appendChild(dot);
  document.body.appendChild(ring);

  let mx = -100, my = -100;
  let rx = -100, ry = -100;
  let active = false;

  window.addEventListener("pointermove", (e) => {
    mx = e.clientX;
    my = e.clientY;
    if (!active) {
      active = true;
      rx = mx;
      ry = my;
      dot.style.opacity = "1";
      ring.style.opacity = "1";
    }
    dot.style.transform = `translate3d(${mx - 3.5}px, ${my - 3.5}px, 0)`;
    const hoverTarget = e.target?.closest("a, button, input, select, textarea, .tab, .pathway-pick-card, .creator-chip");
    ring.classList.toggle("is-hover", Boolean(hoverTarget));
  }, { passive: true });

  window.addEventListener("pointerdown", () => ring.classList.add("is-down"), { passive: true });
  window.addEventListener("pointerup", () => ring.classList.remove("is-down"), { passive: true });
  document.addEventListener("mouseleave", () => {
    dot.style.opacity = "0";
    ring.style.opacity = "0";
    active = false;
  });

  function loop() {
    if (active) {
      rx += (mx - rx) * 0.18;
      ry += (my - ry) * 0.18;
      const half = ring.offsetWidth / 2;
      ring.style.transform = `translate3d(${(rx - half).toFixed(1)}px, ${(ry - half).toFixed(1)}px, 0)`;
    }
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
}

setDefaultDates();
initLiquidGlassFX();
initScrollReveal();
initWordReveals();
initCardStagger();
initScrollChoreography();
initPresentationCardDeck();
initCursorFX();
initPWA();
wireEvents();
refreshAll(false).catch((err) => showToast(err.message, true));

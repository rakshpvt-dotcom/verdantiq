export function initThemeToggle() {
  const root = document.documentElement;
  const btn = document.getElementById("themeToggle");
  const saved = localStorage.getItem("verdantiq-theme");
  const initial = saved === "light" ? "light" : "dark";
  root.setAttribute("data-theme", initial);
  if (btn) btn.setAttribute("aria-pressed", String(initial === "light"));

  if (!btn) return;
  btn.addEventListener("click", () => {
    const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
    root.setAttribute("data-theme", next);
    localStorage.setItem("verdantiq-theme", next);
    btn.setAttribute("aria-pressed", String(next === "light"));
  });
}

export function initLiquidGlassFX() {
  initThemeToggle();

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (!finePointer) return;

  const aura = reducedMotion ? null : document.createElement("div");
  const ring = reducedMotion ? null : document.createElement("div");

  if (!reducedMotion) {
    aura.className = "cursor-aura";
    aura.setAttribute("aria-hidden", "true");
    ring.className = "cursor-ring";
    ring.setAttribute("aria-hidden", "true");
    document.body.append(aura, ring);
  }

  let targetX = -200;
  let targetY = -200;
  let ringX = -200;
  let ringY = -200;
  let auraX = -200;
  let auraY = -200;
  let visible = false;
  let activeSurface = null;
  let activeBtn = null;
  let magnetEl = null;
  let rafId = 0;

  const interactiveSelector = "button, a, select, input, .tab, .glass-btn, .theme-toggle, .tilt-card";
  const magnetSelector = ".glass-btn, .tab, .theme-toggle, a";

  function clearSurface(el) {
    if (!el) return;
    el.style.removeProperty("--rx");
    el.style.removeProperty("--ry");
    el.style.removeProperty("--spec-angle");
  }

  function scheduleTick() {
    if (!rafId) rafId = requestAnimationFrame(tick);
  }

  function tick() {
    rafId = 0;
    let needsMore = false;

    if (activeSurface) {
      const rect = activeSurface.getBoundingClientRect();
      if (rect.width && rect.height) {
        const x = targetX - rect.left;
        const y = targetY - rect.top;
        activeSurface.style.setProperty("--mx", `${((x / rect.width) * 100).toFixed(1)}%`);
        activeSurface.style.setProperty("--my", `${((y / rect.height) * 100).toFixed(1)}%`);
        const angle = Math.atan2(y - rect.height / 2, x - rect.width / 2) * (180 / Math.PI) + 180;
        activeSurface.style.setProperty("--spec-angle", `${angle.toFixed(1)}deg`);

        if (!reducedMotion && activeSurface.classList.contains("tilt-card")) {
          const nx = (x / rect.width - 0.5) * 2;
          const ny = (y / rect.height - 0.5) * 2;
          activeSurface.style.setProperty("--rx", `${(-ny * 1.6).toFixed(2)}deg`);
          activeSurface.style.setProperty("--ry", `${(nx * 1.6).toFixed(2)}deg`);
        }
      }
    }

    if (activeBtn) {
      const rect = activeBtn.getBoundingClientRect();
      if (rect.width && rect.height) {
        activeBtn.style.setProperty("--mx", `${(((targetX - rect.left) / rect.width) * 100).toFixed(1)}%`);
        activeBtn.style.setProperty("--my", `${(((targetY - rect.top) / rect.height) * 100).toFixed(1)}%`);
      }
    }

    if (!reducedMotion && visible) {
      let desiredX = targetX;
      let desiredY = targetY;

      if (magnetEl) {
        const mr = magnetEl.getBoundingClientRect();
        if (mr.width && mr.height) {
          const cx = mr.left + mr.width / 2;
          const cy = mr.top + mr.height / 2;
          desiredX = targetX + (cx - targetX) * 0.35;
          desiredY = targetY + (cy - targetY) * 0.35;
        }
      }

      const dxR = desiredX - ringX;
      const dyR = desiredY - ringY;
      const dxA = targetX - auraX;
      const dyA = targetY - auraY;

      if (Math.abs(dxR) > 0.25 || Math.abs(dyR) > 0.25 || Math.abs(dxA) > 0.25 || Math.abs(dyA) > 0.25) {
        ringX += dxR * 0.28;
        ringY += dyR * 0.28;
        auraX += dxA * 0.16;
        auraY += dyA * 0.16;
        needsMore = true;
      } else {
        ringX = desiredX;
        ringY = desiredY;
        auraX = targetX;
        auraY = targetY;
      }

      ring.style.transform = `translate3d(${ringX.toFixed(1)}px, ${ringY.toFixed(1)}px, 0)`;
      aura.style.transform = `translate3d(${auraX.toFixed(1)}px, ${auraY.toFixed(1)}px, 0)`;
    }

    if (needsMore) scheduleTick();
  }

  document.addEventListener(
    "pointermove",
    (e) => {
      targetX = e.clientX;
      targetY = e.clientY;

      const nextSurface = e.target && e.target.closest(".liquid-glass");
      if (nextSurface !== activeSurface) {
        clearSurface(activeSurface);
        activeSurface = nextSurface;
      }
      activeBtn = e.target && e.target.closest(".glass-btn");
      magnetEl = e.target && e.target.closest(magnetSelector);

      if (!reducedMotion) {
        if (!visible) {
          ringX = auraX = targetX;
          ringY = auraY = targetY;
          visible = true;
          ring.style.opacity = "1";
          aura.style.opacity = "1";
        }
        ring.classList.toggle("is-hover", Boolean(e.target && e.target.closest(interactiveSelector)));
      }

      scheduleTick();
    },
    { passive: true }
  );

  if (!reducedMotion) {
    document.addEventListener("pointerdown", () => ring.classList.add("is-down"), { passive: true });
    document.addEventListener("pointerup", () => ring.classList.remove("is-down"), { passive: true });
    document.addEventListener("mouseleave", () => {
      visible = false;
      clearSurface(activeSurface);
      activeSurface = null;
      activeBtn = null;
      magnetEl = null;
      ring.style.opacity = "0";
      aura.style.opacity = "0";
    });
  }
}

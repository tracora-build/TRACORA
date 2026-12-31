// Vanilla JavaScript UI behaviours. They use event delegation on `document`, so they
// keep working for markup that React renders later. No React state is touched here.
import { notify } from "./toast.js";

/* ---- Sidebar (mobile off-canvas) -------------------------------------- */
function bindSidebar() {
  document.addEventListener("click", (e) => {
    const toggle = e.target.closest("[data-toggle-sidebar]");
    const sidebar = document.getElementById("tc-sidebar");
    if (!sidebar) return;
    if (toggle) {
      const open = sidebar.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
      return;
    }
    // close on backdrop click or after choosing a nav link on small screens
    if (e.target.closest(".tc-backdrop") || e.target.closest(".tc-nav a")) sidebar.classList.remove("is-open");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") document.getElementById("tc-sidebar")?.classList.remove("is-open");
  });
}

/* ---- Copy to clipboard ([data-copy="value"]) -------------------------- */
function bindCopy() {
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-copy]");
    if (!btn) return;
    const value = btn.getAttribute("data-copy");
    try {
      await navigator.clipboard.writeText(value);
      notify.success("Copied to clipboard");
    } catch {
      notify.warning("Clipboard unavailable — select and copy manually");
    }
  });
}

/* ---- Live table filter (input[data-table-filter="#tableId"]) ---------- */
function bindTableFilter() {
  document.addEventListener("input", (e) => {
    const input = e.target.closest("input[data-table-filter]");
    if (!input) return;
    const table = document.querySelector(input.getAttribute("data-table-filter"));
    if (!table) return;
    const q = input.value.trim().toLowerCase();
    let visible = 0;
    table.querySelectorAll("tbody tr[data-row]").forEach((row) => {
      const match = !q || row.textContent.toLowerCase().includes(q);
      row.hidden = !match;
      if (match) visible += 1;
    });
    const counter = document.querySelector(input.getAttribute("data-filter-count") || "");
    if (counter) counter.textContent = q ? `${visible} match${visible === 1 ? "" : "es"} on this page` : "";
  });
}

/* ---- Password strength meter (input[data-strength="#meterId"]) -------- */
export function scorePassword(pw) {
  let s = 0;
  if (pw.length >= 8) s++;
  if (pw.length >= 12) s++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) s++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) s++;
  return pw ? Math.max(1, Math.min(4, s)) : 0;
}
const LABELS = ["", "Weak", "Fair", "Good", "Strong"];
function bindPasswordMeter() {
  document.addEventListener("input", (e) => {
    const input = e.target.closest("input[data-strength]");
    if (!input) return;
    const meter = document.querySelector(input.getAttribute("data-strength"));
    if (!meter) return;
    const level = scorePassword(input.value);
    meter.setAttribute("data-level", String(level));
    const label = meter.nextElementSibling;
    if (label && label.classList.contains("strength-label")) {
      label.textContent = level ? `Strength: ${LABELS[level]} (advisory — the server enforces the real policy)` : "";
    }
  });
}

/* ---- Show / hide password ([data-toggle-password="#inputId"]) --------- */
function bindPasswordToggle() {
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-toggle-password]");
    if (!btn) return;
    const input = document.querySelector(btn.getAttribute("data-toggle-password"));
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.setAttribute("aria-pressed", String(show));
    btn.querySelector("i")?.setAttribute("class", show ? "bi bi-eye-slash" : "bi bi-eye");
  });
}

/* ---- Drag highlight for dropzones ------------------------------------- */
function bindDropzone() {
  ["dragenter", "dragover"].forEach((t) =>
    document.addEventListener(t, (e) => {
      const dz = e.target.closest?.(".dropzone");
      if (dz) { e.preventDefault(); dz.classList.add("is-over"); }
    })
  );
  ["dragleave", "drop"].forEach((t) =>
    document.addEventListener(t, (e) => e.target.closest?.(".dropzone")?.classList.remove("is-over"))
  );
}

/* ---- Idle session timer ------------------------------------------------
   Client-side convenience only: warns and then signs the user out of THIS tab
   after inactivity. Real session expiry is enforced by the backend's JWT. */
let idleTimer, warnTimer;
const IDLE_MS = 30 * 60 * 1000;
const WARN_MS = 28 * 60 * 1000;
export function startIdleWatch(onIdle) {
  stopIdleWatch();
  const reset = () => {
    clearTimeout(idleTimer); clearTimeout(warnTimer);
    warnTimer = setTimeout(() => notify.warning("You will be signed out in 2 minutes due to inactivity."), WARN_MS);
    idleTimer = setTimeout(onIdle, IDLE_MS);
  };
  const events = ["mousemove", "keydown", "click", "touchstart", "scroll"];
  const handler = throttle(reset, 5000);
  events.forEach((ev) => window.addEventListener(ev, handler, { passive: true }));
  reset();
  startIdleWatch._cleanup = () => events.forEach((ev) => window.removeEventListener(ev, handler));
}
export function stopIdleWatch() {
  clearTimeout(idleTimer); clearTimeout(warnTimer);
  startIdleWatch._cleanup?.();
  startIdleWatch._cleanup = null;
}
function throttle(fn, ms) {
  let last = 0;
  return (...a) => { const n = Date.now(); if (n - last > ms) { last = n; fn(...a); } };
}

let started = false;
export function initUi() {
  if (started) return;
  started = true;
  bindSidebar(); bindCopy(); bindTableFilter(); bindPasswordMeter(); bindPasswordToggle(); bindDropzone();
}

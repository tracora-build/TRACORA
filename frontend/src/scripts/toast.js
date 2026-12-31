// Vanilla toast notifications. Uses textContent only (never innerHTML) so server
// messages can never inject markup.
let host;

function getHost() {
  if (host && document.body.contains(host)) return host;
  host = document.createElement("div");
  host.className = "tc-toasts";
  host.setAttribute("role", "region");
  host.setAttribute("aria-label", "Notifications");
  document.body.appendChild(host);
  return host;
}

const ICONS = { success: "bi-check-circle-fill", error: "bi-exclamation-octagon-fill", warning: "bi-exclamation-triangle-fill", info: "bi-info-circle-fill" };

export function toast(message, type = "info", timeout = 5000) {
  const el = document.createElement("div");
  el.className = `tc-toast ${type}`;
  el.setAttribute("role", type === "error" ? "alert" : "status");

  const icon = document.createElement("i");
  icon.className = `bi ${ICONS[type] || ICONS.info}`;
  icon.setAttribute("aria-hidden", "true");
  const msg = document.createElement("div");
  msg.className = "msg";
  msg.textContent = String(message ?? "");
  const close = document.createElement("button");
  close.type = "button";
  close.setAttribute("aria-label", "Dismiss notification");
  close.innerHTML = '<i class="bi bi-x-lg" aria-hidden="true"></i>';
  close.addEventListener("click", () => el.remove());

  el.append(icon, msg, close);
  getHost().appendChild(el);
  if (timeout) setTimeout(() => el.remove(), timeout);
}

export const notify = {
  success: (m) => toast(m, "success"),
  error: (m) => toast(m, "error", 8000),
  warning: (m) => toast(m, "warning", 7000),
  info: (m) => toast(m, "info"),
};

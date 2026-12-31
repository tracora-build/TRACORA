// Small pure helpers: tolerant field access, formatting, validation.

/** First defined, non-empty value among several candidate keys. */
export function f(obj, ...keys) {
  if (!obj) return undefined;
  for (const k of keys) {
    const v = k.split(".").reduce((o, p) => (o == null ? undefined : o[p]), obj);
    if (v !== undefined && v !== null && v !== "") return v;
  }
  return undefined;
}

/** Normalise "list" responses: [..] or { items|data|cases|... : [..] }. */
export function asList(data, ...keys) {
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== "object") return [];
  for (const k of [...keys, "items", "results", "data"]) {
    if (Array.isArray(data[k])) return data[k];
    if (data[k] && typeof data[k] === "object" && Array.isArray(data[k].items)) return data[k].items;
  }
  const arr = Object.values(data).find(Array.isArray);
  return arr || [];
}

export function pageMeta(data) {
  if (!data || Array.isArray(data)) return null;
  const m = data.pagination || data.meta || data;
  const total = m.total ?? m.total_count ?? m.count;
  const pages = m.pages ?? m.total_pages;
  if (total == null && pages == null) return null;
  return { total, pages, page: m.page ?? m.current_page, perPage: m.per_page ?? m.page_size };
}

export function fmtDate(v, withTime = true) {
  if (!v) return "—";
  const d = new Date(v);
  if (isNaN(d)) return String(v);
  return d.toLocaleString(undefined, withTime
    ? { year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" }
    : { year: "numeric", month: "short", day: "2-digit" });
}

export function fmtBytes(n) {
  const num = Number(n);
  if (!Number.isFinite(num) || n === null || n === "") return "—";
  if (num < 1024) return `${num} B`;
  const u = ["KB", "MB", "GB", "TB"];
  let i = -1, v = num;
  do { v /= 1024; i++; } while (v >= 1024 && i < u.length - 1);
  return `${v.toFixed(v < 10 ? 2 : 1)} ${u[i]}`;
}

export function initials(name = "") {
  return name.split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map((s) => s[0].toUpperCase()).join("") || "?";
}

export function displayName(u) {
  if (!u) return "—";
  if (typeof u === "string") return u;
  return f(u, "full_name", "name", "display_name", "username", "email") || (u.id != null ? `User #${u.id}` : "—");
}

export const isEmail = (v) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v || "");

/** Role handling. Role names are UNVERIFIED; admin detection is tolerant. */
export function roleOf(user) {
  const r = f(user, "role", "role.name", "roles.0", "roles.0.name");
  return r ? String(r).toLowerCase() : "";
}
export const isAdmin = (user) => /admin/.test(roleOf(user)) || user?.is_admin === true || user?.is_superuser === true;

/** Map free-text status strings to a visual tone. */
export function toneOf(status) {
  const s = String(status ?? "").toLowerCase();
  if (/(verified|intact|valid|active|open|accepted|approved|complete|success|ok|match|enabled)/.test(s) && !/(un|in)valid|unverified/.test(s)) return "ok";
  if (/(pending|progress|review|invited|processing|awaiting|draft|medium)/.test(s)) return "warn";
  if (/(fail|tamper|mismatch|invalid|reject|denied|revoked|locked|disabled|inactive|suspend|critical|high|unverified|compromis)/.test(s)) return "danger";
  if (/(closed|archived|info)/.test(s)) return "info";
  return "";
}

/**
 * Interpret a backend verification response WITHOUT inventing a verdict.
 * Returns 'pass' | 'fail' | 'unknown'.
 */
export function interpretVerification(data) {
  if (!data || typeof data !== "object") return "unknown";
  const flag = ["verified", "valid", "integrity_ok", "match", "matches", "is_valid", "intact", "ok"].find((k) => typeof data[k] === "boolean");
  if (flag) return data[flag] ? "pass" : "fail";
  const s = String(f(data, "status", "result", "integrity_status", "verification_status") ?? "").toLowerCase();
  if (/(tamper|mismatch|fail|invalid|broken|compromis)/.test(s)) return "fail";
  if (/(verified|valid|intact|match|pass|ok)/.test(s)) return "pass";
  if (data.data && typeof data.data === "object") return interpretVerification(data.data);
  return "unknown";
}

export function validatePassword(pw) {
  if (!pw || pw.length < 8) return "Password must be at least 8 characters.";
  return "";
}

/** SHA-256 of a File, computed locally with the Web Crypto API. */
export const MAX_LOCAL_HASH_BYTES = 512 * 1024 * 1024;
export async function sha256File(file) {
  if (!window.crypto?.subtle) throw new Error("Web Crypto is unavailable (requires HTTPS or localhost).");
  const buf = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Save a Blob response; filename from Content-Disposition when present. */
export function saveBlob(res, fallbackName) {
  const cd = res.headers?.["content-disposition"] || "";
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  const name = (m && decodeURIComponent(m[1])) || fallbackName;
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url; a.download = name.replace(/[\\/:*?"<>|]/g, "_");
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}

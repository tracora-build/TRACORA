// Session persistence.
// Token storage decision: the backend's token delivery (Bearer JWT vs. HttpOnly cookie)
// is unverified. If the backend returns a JWT in the JSON body we keep it in
// **sessionStorage** (cleared when the tab closes, not shared across tabs, never
// written to localStorage). If the backend uses HttpOnly cookies, no token is stored
// at all and requests rely on `withCredentials` (set VITE_API_WITH_CREDENTIALS=true).
const TOKEN_KEY = "tracora.token";
const USER_KEY = "tracora.user";
const STARTED_KEY = "tracora.started";
const BASE_KEY = "tracora.apiBase"; // non-secret, localStorage

export const session = {
  getToken: () => sessionStorage.getItem(TOKEN_KEY),
  getUser() {
    try { return JSON.parse(sessionStorage.getItem(USER_KEY) || "null"); } catch { return null; }
  },
  startedAt: () => sessionStorage.getItem(STARTED_KEY),
  save({ token, user }) {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    if (user) sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    if (!sessionStorage.getItem(STARTED_KEY)) sessionStorage.setItem(STARTED_KEY, new Date().toISOString());
  },
  clear() {
    [TOKEN_KEY, USER_KEY, STARTED_KEY].forEach((k) => sessionStorage.removeItem(k));
  },
};

export function getApiBase() {
  const stored = localStorage.getItem(BASE_KEY);
  const env = import.meta.env?.VITE_API_BASE_URL;
  return (stored || env || "http://localhost:5000/api").replace(/\/+$/, "");
}
export function setApiBase(url) {
  if (url) localStorage.setItem(BASE_KEY, url.trim());
  else localStorage.removeItem(BASE_KEY);
}

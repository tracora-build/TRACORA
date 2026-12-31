// Centralised Axios instance + error normalisation.
import axios from "axios";
import { session, getApiBase } from "./session.js";

export const SESSION_EXPIRED_EVENT = "tracora:session-expired";

const api = axios.create({
  baseURL: getApiBase(),
  timeout: 30000,
  withCredentials: import.meta.env?.VITE_API_WITH_CREDENTIALS === "true",
  headers: { Accept: "application/json" },
});

export function refreshBaseUrl() {
  api.defaults.baseURL = getApiBase();
}

api.interceptors.request.use((config) => {
  config.baseURL = getApiBase();
  const token = session.getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/** Error thrown for every failed call — uniform shape for the UI. */
export class ApiError extends Error {
  constructor(message, { status = 0, code, fields = {}, data, network = false } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.data = data;
    this.network = network;
  }
}

function extractMessage(data) {
  if (!data) return null;
  if (typeof data === "string") return data.length < 300 && !data.trim().startsWith("<") ? data : null;
  const e = data.error;
  if (typeof e === "string") return e;
  return (e && (e.message || e.description)) || data.message || data.msg || data.detail || null;
}
function extractFields(data) {
  const src = data?.errors || data?.error?.details || data?.error?.fields || data?.fields || data?.details;
  if (!src || typeof src !== "object" || Array.isArray(src)) return {};
  const out = {};
  Object.entries(src).forEach(([k, v]) => { out[k] = Array.isArray(v) ? v.join(" ") : typeof v === "string" ? v : ""; });
  return out;
}

api.interceptors.response.use(
  (res) => res,
  async (error) => {
    if (axios.isCancel(error)) return Promise.reject(error);
    const res = error.response;
    if (!res) {
      return Promise.reject(new ApiError(
        `Cannot reach the TRACORA API at ${getApiBase()}. Check that the backend is running, CORS allows this origin, and the API URL is correct.`,
        { network: true }
      ));
    }
    let data = res.data;
    if (data instanceof Blob && data.type.includes("json")) {
      try { data = JSON.parse(await data.text()); } catch { /* keep blob */ }
    }
    const url = error.config?.url || "";
    const isAuthCall = /\/(login|register|login\/mfa|verify-email|password\/forgot|password\/reset|auth\/refresh)/.test(url);

    const retried = error.config?._retry === true;
    if (res.status === 401 && !isAuthCall && session.getToken() && session.getRefreshToken() && !retried) {
      error.config._retry = true;
      try {
        const refreshToken = session.getRefreshToken();
        const refreshResponse = await api.post("/auth/refresh", null, {
          headers: { Authorization: `Bearer ${refreshToken}` },
        });
        const payload = refreshResponse.data?.data || refreshResponse.data;
        if (!payload?.access_token || !payload?.refresh_token) throw new Error("Refresh response did not contain rotated tokens.");
        session.save({ token: payload.access_token, refreshToken: payload.refresh_token });
        error.config.headers = error.config.headers || {};
        error.config.headers.Authorization = `Bearer ${payload.access_token}`;
        return api.request(error.config);
      } catch (_) {
        session.clear();
        window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
      }
    } else if (res.status === 401 && !isAuthCall && session.getToken()) {
      session.clear();
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
    }
    let message = extractMessage(data);
    if (!message) {
      message = {
        400: "The request was rejected as invalid.",
        401: "Your session is missing or has expired. Please sign in again.",
        403: "You do not have permission to perform this action.",
        404: "Not found. If this persists the route may differ from the one configured in src/services/endpoints.js.",
        405: "Method not allowed — the route exists but not for this HTTP method (see src/services/endpoints.js).",
        409: "Conflict with the current state of the resource.",
        413: "The file is too large for the server.",
        422: "The submitted data failed server validation.",
        429: "Too many requests. Please wait and retry.",
      }[res.status] || `Server error (${res.status}).`;
    }
    return Promise.reject(new ApiError(message, { status: res.status, code: data?.error?.code || data?.code, fields: extractFields(data), data }));
  }
);

/** Execute a route definition from endpoints.js. */
export function call(def, { data, params, config } = {}) {
  return api.request({ method: def.method, url: def.url, data, params, ...config });
}

export default api;

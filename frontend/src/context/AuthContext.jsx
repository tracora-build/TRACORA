import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import api, { call, SESSION_EXPIRED_EVENT } from "../services/api.js";
import { EP } from "../services/endpoints.js";
import { session } from "../services/session.js";
import { startIdleWatch, stopIdleWatch } from "../scripts/ui.js";
import { notify } from "../scripts/toast.js";
import { isAdmin as checkAdmin } from "../utils/helpers.js";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

const unwrapUser = (d) => d?.user || d?.data?.user || d?.data || d;
const unwrapPayload = (d) => d?.data && typeof d.data === "object" ? d.data : d;

export function AuthProvider({ children }) {
  const [user, setUser] = useState(session.getUser());
  const [ready, setReady] = useState(!session.getToken() && !session.getUser());

  const clear = useCallback(() => { session.clear(); setUser(null); }, []);

  // Validate any pre-existing session against the backend (never trust stored state).
  useEffect(() => {
    if (ready) return;
    let alive = true;
    call(EP.users.me)
      .then((res) => { if (!alive) return; const u = unwrapUser(res.data); session.save({ user: u }); setUser(u); })
      .catch(() => { if (alive) clear(); })
      .finally(() => alive && setReady(true));
    return () => { alive = false; };
  }, []); // eslint-disable-line

  useEffect(() => {
    const onExpired = () => { clear(); notify.warning("Your session has expired. Please sign in again."); };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, [clear]);

  const logout = useCallback(async (message) => {
    try { await call(EP.auth.logout); } catch { /* best effort; local session is cleared regardless */ }
    clear();
    if (message) notify.info(message);
  }, [clear]);

  useEffect(() => {
    if (!user) { stopIdleWatch(); return; }
    startIdleWatch(() => logout("Signed out due to inactivity."));
    return stopIdleWatch;
  }, [user, logout]);

  /** Finish a login once the backend has granted a session. */
  const establish = useCallback(async (data) => {
    const payload = unwrapPayload(data);
    const token = payload?.access_token || payload?.token || payload?.jwt;
    const refreshToken = payload?.refresh_token;
    let u = payload?.user || unwrapUser(data);
    session.save({ token, refreshToken, user: u || undefined });
    try {
      const res = await call(EP.users.me);
      u = unwrapUser(res.data);
    } catch (e) {
      if (!u) { session.clear(); throw e; }
    }
    session.save({ user: u });
    setUser(u);
    return u;
  }, []);

  const login = useCallback(async (email, password) => {
    const res = await call(EP.auth.login, { data: { email, password } });
    const d = unwrapPayload(res.data);
    const mfaToken = d?.mfa_token || d?.temp_token || d?.challenge_token || d?.mfa_session;
    if (d?.mfa_required || d?.requires_mfa || mfaToken) return { status: "mfa", challenge: { mfa_token: mfaToken, email } };
    if (!(d?.access_token || d?.token || d?.jwt || d?.data?.access_token || d?.user)) {
      return { status: "unknown", data: d };
    }
    await establish(d);
    return { status: "ok" };
  }, [establish]);

  const verifyMfa = useCallback(async (challenge, code, recovery = false) => {
    const payload = { ...challenge, [recovery ? "recovery_code" : "code"]: code.trim() };
    const res = await call(EP.mfa.loginVerify, { data: payload });
    await establish(res.data);
  }, [establish]);

  const refreshUser = useCallback(async () => {
    const res = await call(EP.users.me);
    const u = unwrapUser(res.data);
    session.save({ user: u });
    setUser(u);
    return u;
  }, []);

  const stepUp = useCallback(async (password, code, recovery = false) => {
    const payload = { password };
    if (code?.trim()) {
      if (recovery) payload.recovery_code = code.trim();
      else payload.code = code.trim();
    }
    const res = await call(EP.auth.stepUp, { data: payload });
    return res.data?.data || res.data;
  }, []);

  const value = useMemo(() => ({
    user, ready, isAuthenticated: !!user, isAdmin: checkAdmin(user),
    login, verifyMfa, logout, refreshUser, stepUp, api,
  }), [user, ready, login, verifyMfa, logout, refreshUser, stepUp]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

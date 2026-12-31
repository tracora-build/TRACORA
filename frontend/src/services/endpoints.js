/* ============================================================================
   TRACORA — BACKEND CONTRACT MANIFEST  (single source of truth for the frontend)

   ⚠ STATUS: UNVERIFIED.
   The backend source was NOT available when this frontend was written. The only
   verified facts are the route module file names visible in
   backend/app/routes/ :
     acquisition, audit, auth, case, custody, dashboard, evidence,
     investigator, mfa, report, transfer, user

   Every path, HTTP method and payload below is an informed ASSUMPTION based on
   those module names. Nothing else in the UI hard-codes a URL, so reconciling
   with the real backend means editing THIS FILE ONLY (paths, methods, params).
   Use  Admin ▸ API Diagnostics  to probe which of these routes actually exist.
   Set `verified: true` per route once checked against the Flask blueprints.
   ========================================================================== */

const r = (method, url, extra = {}) => ({ method, url, verified: false, ...extra });

export const EP = {
  auth: {
    register: r("post", "/auth/register"),
    login: r("post", "/auth/login"),
    logout: r("post", "/auth/logout"),
    me: r("get", "/auth/me"),
    verifyEmail: r("post", "/auth/verify-email"),
    resendVerification: r("post", "/auth/resend-verification"),
    forgotPassword: r("post", "/auth/forgot-password"),
    resetPassword: r("post", "/auth/reset-password"),
    changePassword: r("post", "/auth/change-password"),
  },
  mfa: {
    setup: r("post", "/mfa/setup"),
    enable: r("post", "/mfa/verify"),
    loginVerify: r("post", "/mfa/login"),
    disable: r("post", "/mfa/disable"),
    recoveryCodes: r("post", "/mfa/recovery-codes"),
  },
  dashboard: { summary: r("get", "/dashboard") },
  cases: {
    list: r("get", "/cases"),
    create: r("post", "/cases"),
    get: (id) => r("get", `/cases/${id}`),
    update: (id) => r("put", `/cases/${id}`),
    members: (id) => r("get", `/cases/${id}/members`),
    removeMember: (id, uid) => r("delete", `/cases/${id}/members/${uid}`),
    invitations: (id) => r("get", `/cases/${id}/invitations`),
    invite: (id) => r("post", `/cases/${id}/invitations`),
    acceptInvitation: r("post", "/cases/invitations/accept"),
  },
  evidence: {
    list: r("get", "/evidence"),
    get: (id) => r("get", `/evidence/${id}`),
    verify: (id) => r("post", `/evidence/${id}/verify`),
    download: (id) => r("get", `/evidence/${id}/download`),
  },
  acquisition: { upload: r("post", "/acquisition") },
  custody: { chain: (evidenceId) => r("get", `/custody/${evidenceId}`) },
  transfers: {
    list: r("get", "/transfers"),
    create: r("post", "/transfers"),
    accept: (id) => r("post", `/transfers/${id}/accept`),
    reject: (id) => r("post", `/transfers/${id}/reject`),
  },
  audit: {
    list: r("get", "/audit"),
    get: (id) => r("get", `/audit/${id}`),
    verify: r("get", "/audit/verify"),
  },
  reports: {
    case: (id) => r("get", `/reports/case/${id}`),
    evidence: (id) => r("get", `/reports/evidence/${id}`),
    audit: r("get", "/reports/audit"),
  },
  investigators: {
    list: r("get", "/investigators"),
    get: (id) => r("get", `/investigators/${id}`),
  },
  users: {
    list: r("get", "/users"),
    get: (id) => r("get", `/users/${id}`),
    update: (id) => r("patch", `/users/${id}`),
    updateMe: r("patch", "/users/me"),
  },
};

/** Flat list of parameter-free routes used by the diagnostics page. */
export function probeableRoutes() {
  const out = [];
  Object.entries(EP).forEach(([group, routes]) => {
    Object.entries(routes).forEach(([name, def]) => {
      if (typeof def === "function") return; // needs an id — not probed
      out.push({ group, name, ...def });
    });
  });
  return out;
}

export function parameterisedRoutes() {
  const out = [];
  Object.entries(EP).forEach(([group, routes]) => {
    Object.entries(routes).forEach(([name, def]) => {
      if (typeof def !== "function") return;
      const sample = def(...Array(def.length).fill(":id"));
      out.push({ group, name, ...sample });
    });
  });
  return out;
}

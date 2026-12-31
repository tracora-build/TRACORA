const r = (method, url, extra = {}) => ({ method, url, verified: true, ...extra });

export const EP = {
  auth: {
    register: r("post", "/auth/register"),
    login: r("post", "/auth/login"),
    logout: r("post", "/auth/logout"),
    verifyEmail: r("post", "/auth/verify-email"),
    resendVerification: r("post", "/auth/resend-verification"),
    refresh: r("post", "/auth/refresh"),
    changePassword: r("post", "/auth/password/change"),
    forgotPassword: r("post", "/auth/password/forgot"),
    resetPassword: r("post", "/auth/password/reset"),
    sessions: r("get", "/auth/sessions"),
    revokeSession: (id) => r("delete", `/auth/sessions/${id}`),
    logoutAll: r("post", "/auth/logout-all"),
    stepUp: r("post", "/auth/step-up"),
  },
  mfa: {
    setup: r("post", "/mfa/setup"),
    status: r("get", "/mfa/status"),
    enable: r("post", "/mfa/confirm"),
    loginVerify: r("post", "/auth/login/mfa"),
    disable: r("post", "/mfa/disable"),
    recoveryCodes: r("post", "/mfa/recovery-codes/regenerate"),
  },
  dashboard: { summary: r("get", "/dashboard") },
  cases: {
    list: r("get", "/cases"),
    create: r("post", "/cases"),
    get: (id) => r("get", `/cases/${id}`),
    update: (id) => r("patch", `/cases/${id}`),
    close: (id) => r("post", `/cases/${id}/close`),
    archive: (id) => r("post", `/cases/${id}/archive`),
    activity: (id) => r("get", `/cases/${id}/activity`),
    members: (id) => r("get", `/cases/${id}/members`),
    removeMember: (id, uid) => r("delete", `/cases/${id}/members/${uid}`),
    invitations: (id) => r("get", `/cases/${id}/invitations`),
    invite: (id) => r("post", `/cases/${id}/invitations`),
    revokeInvitation: (caseId, invitationId) => r("delete", `/cases/${caseId}/invitations/${invitationId}`),
    myInvitations: r("get", "/invitations"),
    acceptInvitation: (id) => r("post", `/invitations/${id}/accept`),
    rejectInvitation: (id) => r("post", `/invitations/${id}/reject`),
  },
  evidence: {
    list: (caseId) => r("get", `/cases/${caseId}/evidence`),
    get: (id) => r("get", `/evidence/${id}`),
    verify: (id) => r("post", `/evidence/${id}/verify`),
    update: (id) => r("patch", `/evidence/${id}`),
    updateStatus: (id) => r("patch", `/evidence/${id}/status`),
    download: (id) => r("get", `/evidence/${id}/download-url`),
    derivatives: (id) => r("get", `/evidence/${id}/derivatives`),
  },
  acquisition: { upload: (caseId) => r("post", `/cases/${caseId}/acquisitions`) },
  custody: { chain: (evidenceId) => r("get", `/evidence/${evidenceId}/custody`),
    verify: (evidenceId) => r("get", `/evidence/${evidenceId}/custody/verify`),
    case: (caseId) => r("get", `/cases/${caseId}/custody`) },
  transfers: {
    list: r("get", "/transfers"),
    create: (evidenceId) => r("post", `/evidence/${evidenceId}/transfers`),
    request: (evidenceId) => r("post", `/evidence/${evidenceId}/transfer-requests`),
    history: (evidenceId) => r("get", `/evidence/${evidenceId}/transfers`),
    accept: (id) => r("post", `/transfers/${id}/accept`),
    reject: (id) => r("post", `/transfers/${id}/reject`),
    cancel: (id) => r("post", `/transfers/${id}/cancel`),
  },
  audit: {
    list: r("get", "/audit/logs"),
    get: (id) => r("get", `/audit/${id}`),
    verify: r("get", "/audit/verify"),
  },
  reports: {
    case: (id) => r("get", `/cases/${id}/report.pdf`),
    verify: r("post", "/reports/verify"),
  },
  investigators: {
    list: r("get", "/investigators"),
    get: (id) => r("get", `/investigators/${id}`),
  },
  users: {
    list: r("get", "/users"),
    get: (id) => r("get", `/users/${id}`),
    setStatus: (id) => r("patch", `/users/${id}/status`),
    setRole: (id) => r("patch", `/users/${id}/role`),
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

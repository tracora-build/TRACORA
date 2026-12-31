import { useState } from "react";
import { Link } from "react-router-dom";
import { call } from "../../services/api.js";
import api from "../../services/api.js";
import { EP, probeableRoutes, parameterisedRoutes } from "../../services/endpoints.js";
import { getApiBase } from "../../services/session.js";
import { useFetch } from "../../hooks/useFetch.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { PageHeader, Panel, Stat, StatusBadge } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState, FormAlert } from "../../components/common/Feedback.jsx";
import DataTable, { Pager } from "../../components/tables/DataTable.jsx";
import Modal from "../../components/common/Modal.jsx";
import { Field, fieldError } from "../../components/forms/Field.jsx";
import { AuditDetail, AuditVerify, auditAction, auditActor } from "../audit/AuditPage.jsx";
import { asList, displayName, f, fmtDate, pageMeta, roleOf, isAdmin } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

/** Active flag derived from whichever representation the backend uses. */
const activeOf = (u) => (typeof u.is_active === "boolean" ? u.is_active : typeof u.active === "boolean" ? u.active : f(u, "status") ? !/(disabled|inactive|suspend|locked|deactivated)/i.test(u.status) : undefined);
const mfaOf = (u) => (typeof u.mfa_enabled === "boolean" ? u.mfa_enabled : undefined);
const verifiedOf = (u) => (typeof u.email_verified === "boolean" ? u.email_verified : typeof u.is_verified === "boolean" ? u.is_verified : undefined);

export function AdminHome() {
  const users = useFetch(() => call(EP.users.list, { params: { per_page: 200 } }));
  const list = asList(users.data, "users");
  const meta = pageMeta(users.data);
  const count = (fn) => (users.data ? list.filter(fn).length : null);
  return (
    <>
      <PageHeader eyebrow="Administration" title="Admin console" subtitle="Figures are computed from the records the backend returns — nothing is estimated." />
      {users.loading ? <Loading rows={2} /> : users.error ? <Panel><ErrorState error={users.error} onRetry={users.reload} title="Admin data unavailable" /></Panel> : (
        <div className="row g-3 mb-4">
          <div className="col-6 col-lg-3"><Stat label="Users" value={meta?.total ?? list.length} note={meta?.total > list.length ? `${list.length} loaded` : undefined} to="/admin/users" /></div>
          <div className="col-6 col-lg-3"><Stat label="Active" value={count((u) => activeOf(u) === true)} /></div>
          <div className="col-6 col-lg-3"><Stat label="Unverified email" value={count((u) => verifiedOf(u) === false)} /></div>
          <div className="col-6 col-lg-3"><Stat label="MFA enabled" value={count((u) => mfaOf(u) === true)} note={list.some((u) => mfaOf(u) !== undefined) ? undefined : "Field not exposed by API"} /></div>
        </div>)}
      <div className="row g-3">
        {[["bi-person-gear", "User management", "Roles and account status.", "/admin/users"], ["bi-activity", "Security monitoring", "Authentication and access events.", "/admin/security"], ["bi-plug", "API diagnostics", "Probe backend routes used by this UI.", "/admin/diagnostics"]].map(([i, t, d, to]) => (
          <div className="col-md-4" key={to}><Link to={to} className="panel d-block p-3 h-100 text-reset"><i className={`bi ${i} fs-4 text-info`} /><h3 className="h6 mt-2">{t}</h3><p className="small text-muted-tc mb-0">{d}</p></Link></div>))}
        <div className="col-12"><Panel title="Audit chain"><div className="d-flex flex-wrap align-items-center gap-3"><span className="small text-muted-tc">Ask the backend to verify the tamper-evidence of the audit trail.</span><AuditVerify /></div></Panel></div>
      </div>
    </>
  );
}

export function UsersPage() {
  const { user: me } = useAuth();
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useFetch(() => call(EP.users.list, { params: { page } }), [page]);
  const [edit, setEdit] = useState(null);
  const rows = asList(data, "users"); const meta = pageMeta(data);
  const cols = [
    { key: "n", header: "User", render: (u) => <><div className="cell-title">{displayName(u)}</div><div className="cell-sub">{f(u, "email")}</div></> },
    { key: "r", header: "Role", render: (u) => <StatusBadge value={roleOf(u)} tone="info" /> },
    { key: "a", header: "Account", render: (u) => <StatusBadge value={activeOf(u) === undefined ? undefined : activeOf(u) ? "active" : "disabled"} /> },
    { key: "v", header: "Email", render: (u) => <StatusBadge value={verifiedOf(u) === undefined ? undefined : verifiedOf(u) ? "verified" : "unverified"} /> },
    { key: "m", header: "MFA", render: (u) => <StatusBadge value={mfaOf(u) === undefined ? undefined : mfaOf(u) ? "enabled" : "off"} tone={mfaOf(u) ? "ok" : "warn"} /> },
    { key: "l", header: "Last login", render: (u) => fmtDate(f(u, "last_login_at", "last_login")) },
    { key: "x", header: "", render: (u) => <button className="btn btn-ghost btn-sm" onClick={(e) => { e.stopPropagation(); setEdit(u); }}><i className="bi bi-pencil me-1" />Manage</button> },
  ];
  return (
    <>
      <PageHeader eyebrow="Administration" title="User management" subtitle="Changes are validated and authorised by the backend; non-administrators will receive a 403." />
      <Panel flush>{loading ? <Loading rows={5} /> : error ? <ErrorState error={error} onRetry={reload} /> : (
        <><DataTable columns={cols} rows={rows} filterPlaceholder="Filter users…" caption="Users" empty={<EmptyState icon="bi-people" title="No users" />} />
          <Pager page={page} onPage={setPage} total={meta?.total} hasMore={meta?.pages ? page < meta.pages : false} /></>)}</Panel>
      <UserModal user={edit} isSelf={edit && String(edit.id) === String(me?.id)} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />
    </>
  );
}

function UserModal({ user: u, isSelf, onClose, onSaved }) {
  const { stepUp } = useAuth();
  const [role, setRole] = useState(null); const [active, setActive] = useState(null);
  const [password, setPassword] = useState(""); const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false); const [error, setError] = useState(null);
  const open = !!u;
  const roleVal = role ?? (u ? roleOf(u) : ""); const activeVal = active ?? (u ? activeOf(u) : undefined);
  const close = () => { setRole(null); setActive(null); setPassword(""); setCode(""); setError(null); onClose(); };

  const save = async (e) => {
    e.preventDefault();
    const roleChanged = roleVal && roleVal !== roleOf(u);
    const activeChanged = activeVal !== undefined && activeVal !== activeOf(u);
    if (!roleChanged && !activeChanged) { setError("No changes to save."); return; }
    setBusy(true); setError(null);
    try {
      if (roleChanged) {
        await stepUp(password, code);
        await call(EP.users.setRole(u.id), { data: { role: roleVal.trim() } });
      }
      if (activeChanged) await call(EP.users.setStatus(u.id), { data: { is_active: activeVal } });
      notify.success("User updated."); setRole(null); setActive(null); onSaved();
    }
    catch (err) { setError(err); } finally { setBusy(false); }
  };

  return (
    <Modal open={open} onClose={close} title={`Manage ${u ? displayName(u) : ""}`}
      footer={<><button className="btn btn-ghost" onClick={close}>Cancel</button><button form="user-form" className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save changes"}</button></>}>
      <form id="user-form" onSubmit={save}>
        <FormAlert error={error} />
        {isSelf && <div className="alert alert-warning small">This is your own account. Changing your role or disabling it could lock you out.</div>}
        <Field label="Role" list="role-opts" value={roleVal} onChange={(e) => setRole(e.target.value)} error={fieldError(error, "role")} hint="Must be a role name defined by the backend." />
        <datalist id="role-opts"><option value="admin" /><option value="investigator" /></datalist>
        {roleChanged && (
          <>
            <PasswordField label="Current password" name="admin-step-up-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            <Field label="Authenticator code (if MFA is enabled)" name="admin-step-up-code" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" />
          </>
        )}
        {activeVal !== undefined && (
          <div className="form-check form-switch"><input className="form-check-input" type="checkbox" role="switch" id="u-active" checked={!!activeVal} disabled={isSelf} onChange={(e) => setActive(e.target.checked)} />
            <label className="form-check-label" htmlFor="u-active">Account active</label></div>)}
      </form>
    </Modal>
  );
}

const SECURITY_RE = /(login|logout|mfa|2fa|password|auth|denied|forbidden|unauthori[sz]ed|lock|fail|token|role|permission|register|verify)/i;
export function SecurityPage() {
  const [page, setPage] = useState(1); const [only, setOnly] = useState(true); const [sel, setSel] = useState(null);
  const { data, loading, error, reload } = useFetch(() => call(EP.audit.list, { params: { page } }), [page]);
  const all = asList(data, "logs", "audit_logs", "events"); const meta = pageMeta(data);
  const rows = only ? all.filter((a) => SECURITY_RE.test(`${auditAction(a)} ${f(a, "status", "outcome", "result") ?? ""}`)) : all;
  const failures = rows.filter((a) => /(fail|denied|forbidden|invalid|locked|error)/i.test(`${auditAction(a)} ${f(a, "status", "outcome", "result") ?? ""}`)).length;
  const cols = [
    { key: "t", header: "Timestamp", render: (a) => <span className="mono">{fmtDate(f(a, "timestamp", "created_at"))}</span> },
    { key: "e", header: "Event", render: (a) => <span className="cell-title" style={{ textTransform: "capitalize" }}>{auditAction(a)}</span> },
    { key: "u", header: "Actor", render: auditActor },
    { key: "ip", header: "IP", render: (a) => <span className="mono text-faint">{f(a, "ip_address", "ip") ?? "—"}</span> },
    { key: "s", header: "Outcome", render: (a) => <StatusBadge value={f(a, "status", "outcome", "result")} /> },
  ];
  return (
    <>
      <PageHeader eyebrow="Administration" title="Security monitoring" subtitle="Authentication and access events drawn from the audit trail. The backend exposes no dedicated security-event route; classification here is a client-side keyword filter."
        actions={<AuditVerify />} />
      <div className="row g-3 mb-3">
        <div className="col-6 col-md-3"><Stat label="Events on page" value={all.length} /></div>
        <div className="col-6 col-md-3"><Stat label="Security-related" value={all.filter((a) => SECURITY_RE.test(auditAction(a))).length} /></div>
        <div className="col-6 col-md-3"><Stat label="Failure-like shown" value={failures} /></div>
      </div>
      <Panel flush>
        {loading ? <Loading rows={5} /> : error ? <ErrorState error={error} onRetry={reload} /> : (
          <><DataTable columns={cols} rows={rows} onRowClick={setSel} caption="Security events" toolbar={<div className="form-check form-switch m-0"><input className="form-check-input" type="checkbox" role="switch" id="sec-only" checked={only} onChange={(e) => setOnly(e.target.checked)} /><label className="form-check-label small" htmlFor="sec-only">Security events only</label></div>}
            empty={<EmptyState icon="bi-shield-check" title="No matching events on this page" />} />
            <Pager page={page} onPage={setPage} total={meta?.total} hasMore={meta?.pages ? page < meta.pages : false} /></>)}
      </Panel>
      <AuditDetail record={sel} onClose={() => setSel(null)} />
    </>
  );
}

export function DiagnosticsPage() {
  const [results, setResults] = useState({}); const [running, setRunning] = useState(false);
  const routes = probeableRoutes(); const dynamic = parameterisedRoutes();

  const probe = async () => {
    setRunning(true); setResults({});
    for (const r of routes) {
      const key = `${r.group}.${r.name}`;
      try {
        const res = await api.request({ method: "OPTIONS", url: r.url, validateStatus: () => true });
        setResults((p) => ({ ...p, [key]: { status: res.status, allow: res.headers?.allow || res.headers?.["access-control-allow-methods"] } }));
      } catch (e) { setResults((p) => ({ ...p, [key]: { error: e.message?.slice(0, 120) || "unreachable" } })); }
    }
    setRunning(false);
  };
  const verdict = (r) => !r ? ["", "not probed"] : r.error ? ["danger", "no response (route missing, CORS or server down)"] : r.status === 404 ? ["danger", "route not found (404)"] : r.status < 400 ? ["ok", `route exists (${r.status})`] : r.status === 401 || r.status === 403 ? ["ok", `route exists (${r.status})`] : ["warn", `HTTP ${r.status}`];

  return (
    <>
      <PageHeader eyebrow="Administration" title="API diagnostics" subtitle="This UI's backend contract is unverified (see src/services/endpoints.js). Probe sends HTTP OPTIONS to each parameter-free route — it does not read or modify data."
        actions={<button className="btn btn-primary" onClick={probe} disabled={running}><i className="bi bi-broadcast me-2" />{running ? "Probing…" : "Probe routes"}</button>} />
      <div className="alert alert-info small"><strong>API base:</strong> <span className="mono">{getApiBase()}</span> · A <span className="mono">404</span> means the path in <span className="mono">endpoints.js</span> differs from the Flask blueprint URL. A <span className="mono">405</span> on the real request means the method differs. Fix the manifest, no page code needs changing.</div>
      <Panel flush>
        <DataTable filter={false} caption="API routes" rows={routes.map((r) => ({ ...r, id: `${r.group}.${r.name}` }))} columns={[
          { key: "g", header: "Module", render: (r) => <span className="mono">{r.group}</span> }, { key: "n", header: "Operation", render: (r) => r.name },
          { key: "m", header: "Method", render: (r) => <span className="mono text-uppercase">{r.method}</span> }, { key: "u", header: "Assumed path", render: (r) => <span className="mono">{r.url}</span> },
          { key: "s", header: "Probe result", render: (r) => { const [t, l] = verdict(results[r.id]); return <StatusBadge value={l} tone={t || undefined} />; } }]} />
      </Panel>
      <Panel title="Routes requiring an ID (not probed)" className="mt-3" flush>
        <DataTable filter={false} rows={dynamic.map((r) => ({ ...r, id: `${r.group}.${r.name}` }))} columns={[
          { key: "g", header: "Module", render: (r) => <span className="mono">{r.group}</span> }, { key: "n", header: "Operation", render: (r) => r.name },
          { key: "m", header: "Method", render: (r) => <span className="mono text-uppercase">{r.method}</span> }, { key: "u", header: "Assumed path", render: (r) => <span className="mono">{r.url}</span> }]} />
      </Panel>
    </>
  );
}

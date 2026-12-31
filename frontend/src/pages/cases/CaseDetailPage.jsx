import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { PageHeader, Panel, StatusBadge, Tabs, KeyValue, RawJson } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState, FormAlert } from "../../components/common/Feedback.jsx";
import { Field, fieldError } from "../../components/forms/Field.jsx";
import EvidenceTable from "../evidence/EvidenceTable.jsx";
import CaseFormModal from "./CaseFormModal.jsx";
import { asList, displayName, f, fmtDate, isEmail } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function CaseDetailPage() {
  const { id } = useParams();
  const [tab, setTab] = useState("overview");
  const [editing, setEditing] = useState(false);
  const { data, loading, error, reload } = useFetch(() => call(EP.cases.get(id)), [id]);
  const c = data && (data.case || (data.data && !Array.isArray(data.data) ? data.data : data));

  if (loading) return <Loading label="Loading case…" rows={4} />;
  if (error) return <Panel><ErrorState error={error} onRetry={reload} title="Case unavailable" /></Panel>;

  const title = f(c, "title", "name", "case_number") ?? `Case #${id}`;
  return (
    <>
      <PageHeader crumbs={[{ label: "Cases", to: "/cases" }, { label: title }]} eyebrow={`Case ${f(c, "case_number", "id") ?? id}`} title={title}
        subtitle={c.description}
        actions={<><StatusBadge value={f(c, "status")} /><button className="btn btn-ghost" onClick={() => setEditing(true)}><i className="bi bi-pencil me-2" />Edit</button>
          <Link className="btn btn-ghost" to={`/reports?case=${id}`}><i className="bi bi-file-earmark-text me-2" />Report</Link>
          <Link className="btn btn-primary" to={`/evidence/acquire?case=${id}`}><i className="bi bi-cloud-arrow-up me-2" />Acquire evidence</Link></>} />
      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview", icon: "bi-card-text" }, { id: "evidence", label: "Evidence", icon: "bi-hdd-stack" },
        { id: "members", label: "Members", icon: "bi-people" }, { id: "invitations", label: "Invitations", icon: "bi-envelope-plus" }]} />
      {tab === "overview" && (
        <div className="row g-3">
          <div className="col-lg-7"><Panel title="Case details"><KeyValue items={[
            ["Title", title], ["Reference", f(c, "case_number", "reference")], ["Status", <StatusBadge value={f(c, "status")} />], ["Priority", <StatusBadge value={f(c, "priority")} />],
            ["Lead investigator", displayName(f(c, "owner", "lead", "created_by"))], ["Opened", fmtDate(f(c, "created_at"))], ["Last updated", fmtDate(f(c, "updated_at"))]]} /></Panel></div>
          <div className="col-lg-5"><Panel title="Record"><RawJson data={c} /></Panel></div>
        </div>
      )}
      {tab === "evidence" && <CaseEvidence caseId={id} />}
      {tab === "members" && <Members caseId={id} />}
      {tab === "invitations" && <Invitations caseId={id} />}
      <CaseFormModal open={editing} existing={c} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); notify.success("Case updated."); reload(); }} />
    </>
  );
}

function CaseEvidence({ caseId }) {
  const { data, loading, error, reload } = useFetch(() => call(EP.evidence.list, { params: { case_id: caseId } }), [caseId]);
  return <Panel flush>{loading ? <Loading rows={3} /> : error ? <ErrorState error={error} onRetry={reload} /> : <EvidenceTable rows={asList(data, "evidence")} caseId={caseId} />}</Panel>;
}

function Members({ caseId }) {
  const { user } = useAuth();
  const { data, loading, error, reload } = useFetch(() => call(EP.cases.members(caseId)), [caseId]);
  const rows = asList(data, "members");
  const remove = async (m) => {
    const uid = f(m, "user_id", "user.id", "id");
    if (!window.confirm(`Remove ${displayName(m.user || m)} from this case?`)) return;
    try { await call(EP.cases.removeMember(caseId, uid)); notify.success("Member removed."); reload(); } catch (e) { notify.error(e.message); }
  };
  return (
    <Panel title="Case members" flush>
      {loading ? <Loading rows={3} /> : error ? <ErrorState error={error} onRetry={reload} /> : rows.length === 0 ? <EmptyState icon="bi-people" title="No members listed" /> : (
        <ul className="list-plain">{rows.map((m, i) => {
          const u = m.user || m;
          return (
            <li className="list-row" key={m.id ?? i}>
              <div><div className="cell-title">{displayName(u)}</div><div className="small text-faint">{f(u, "email")}</div></div>
              <div className="d-flex align-items-center gap-3"><StatusBadge value={f(m, "role", "case_role")} tone="info" />
                {String(f(u, "id")) !== String(user?.id) && <button className="btn btn-danger-soft btn-sm" onClick={() => remove(m)} aria-label={`Remove ${displayName(u)}`}><i className="bi bi-person-dash" /></button>}</div>
            </li>);
        })}</ul>)}
    </Panel>
  );
}

function Invitations({ caseId }) {
  const { data, loading, error, reload } = useFetch(() => call(EP.cases.invitations(caseId)), [caseId]);
  const [email, setEmail] = useState(""); const [role, setRole] = useState("");
  const [err, setErr] = useState(""); const [apiErr, setApiErr] = useState(null); const [busy, setBusy] = useState(false);

  const invite = async (e) => {
    e.preventDefault();
    if (!isEmail(email)) { setErr("Enter a valid email address."); return; }
    setErr(""); setApiErr(null); setBusy(true);
    try { await call(EP.cases.invite(caseId), { data: { email: email.trim(), ...(role.trim() && { role: role.trim() }) } }); notify.success("Invitation submitted."); setEmail(""); setRole(""); reload(); }
    catch (e2) { setApiErr(e2); } finally { setBusy(false); }
  };
  const rows = asList(data, "invitations");
  return (
    <div className="row g-3">
      <div className="col-lg-5"><Panel title="Invite an investigator">
        <form onSubmit={invite} noValidate><FormAlert error={apiErr} />
          <Field label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} error={err || fieldError(apiErr, "email")} required />
          <Field label="Case role" value={role} onChange={(e) => setRole(e.target.value)} hint="Optional — must match a role the backend defines." error={fieldError(apiErr, "role")} />
          <button className="btn btn-primary" disabled={busy}>{busy ? "Sending…" : "Send invitation"}</button></form>
      </Panel></div>
      <div className="col-lg-7"><Panel title="Invitations" flush>
        {loading ? <Loading rows={3} /> : error ? <ErrorState error={error} onRetry={reload} /> : rows.length === 0 ? <EmptyState icon="bi-envelope" title="No invitations" /> : (
          <ul className="list-plain">{rows.map((i, k) => (
            <li className="list-row" key={i.id ?? k}><div><div className="cell-title">{f(i, "email", "invitee_email") ?? displayName(i.user)}</div><div className="small text-faint">Sent {fmtDate(f(i, "created_at", "sent_at"))}{f(i, "expires_at") ? ` · expires ${fmtDate(i.expires_at)}` : ""}</div></div><StatusBadge value={f(i, "status") ?? "pending"} /></li>))}</ul>)}
      </Panel></div>
    </div>
  );
}

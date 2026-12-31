import { useState } from "react";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, StatusBadge, KeyValue, HashChip, RawJson } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState, FormAlert } from "../../components/common/Feedback.jsx";
import DataTable, { Pager } from "../../components/tables/DataTable.jsx";
import Modal from "../../components/common/Modal.jsx";
import { asList, displayName, f, fmtDate, interpretVerification, pageMeta } from "../../utils/helpers.js";

export const auditAction = (a) => String(f(a, "action", "event_type", "event", "type") ?? "event").replace(/[._]/g, " ");
export const auditActor = (a) => displayName(f(a, "actor", "user", "performed_by") ?? f(a, "user_email", "actor_email", "user_id"));

export default function AuditPage() {
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({ action: "", from: "", to: "" });
  const [applied, setApplied] = useState(filters);
  const [selected, setSelected] = useState(null);
  const { data, loading, error, reload } = useFetch(() => call(EP.audit.list, { params: { page, ...Object.fromEntries(Object.entries(applied).filter(([, v]) => v)) } }), [page, applied]);
  const rows = asList(data, "logs", "audit_logs", "events");
  const meta = pageMeta(data);

  const cols = [
    { key: "t", header: "Timestamp", render: (a) => <span className="mono">{fmtDate(f(a, "timestamp", "created_at"))}</span> },
    { key: "a", header: "Event", render: (a) => <span className="cell-title" style={{ textTransform: "capitalize" }}>{auditAction(a)}</span> },
    { key: "u", header: "Actor", render: auditActor },
    { key: "r", header: "Resource", render: (a) => <span className="text-muted-tc">{[f(a, "resource_type", "entity_type", "target_type"), f(a, "resource_id", "entity_id", "target_id")].filter(Boolean).join(" #") || "—"}</span> },
    { key: "ip", header: "IP", render: (a) => <span className="mono text-faint">{f(a, "ip_address", "ip") ?? "—"}</span> },
    { key: "s", header: "Outcome", render: (a) => <StatusBadge value={f(a, "status", "outcome", "result")} /> },
  ];

  return (
    <>
      <PageHeader eyebrow="Accountability" title="Audit log" subtitle="Immutable record of security- and evidence-relevant actions. Filters are sent to the backend; unsupported filters are ignored by the server."
        actions={<AuditVerify />} />
      <Panel flush>
        <form className="tc-toolbar" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(filters); }}>
          <input className="form-control form-control-sm" style={{ maxWidth: 200 }} placeholder="Action (e.g. login)" aria-label="Action filter" value={filters.action} onChange={(e) => setFilters({ ...filters, action: e.target.value })} />
          <input type="date" className="form-control form-control-sm" style={{ maxWidth: 160 }} aria-label="From date" value={filters.from} onChange={(e) => setFilters({ ...filters, from: e.target.value })} />
          <input type="date" className="form-control form-control-sm" style={{ maxWidth: 160 }} aria-label="To date" value={filters.to} onChange={(e) => setFilters({ ...filters, to: e.target.value })} />
          <button className="btn btn-ghost btn-sm">Apply</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { const z = { action: "", from: "", to: "" }; setFilters(z); setApplied(z); setPage(1); }}>Clear</button>
        </form>
        {loading ? <Loading rows={6} label="Loading audit events…" /> : error ? <ErrorState error={error} onRetry={reload} /> : (
          <><DataTable columns={cols} rows={rows} onRowClick={setSelected} filterPlaceholder="Search this page…" caption="Audit events"
            empty={<EmptyState icon="bi-journal-check" title="No audit events match">Adjust the filters or date range.</EmptyState>} />
            <Pager page={page} onPage={setPage} total={meta?.total} hasMore={meta?.pages ? page < meta.pages : false} /></>)}
      </Panel>
      <AuditDetail record={selected} onClose={() => setSelected(null)} />
    </>
  );
}

export function AuditDetail({ record: a, onClose }) {
  return (
    <Modal open={!!a} onClose={onClose} title="Audit event" wide footer={<button className="btn btn-ghost" onClick={onClose}>Close</button>}>
      {a && (<>
        <KeyValue items={[["Event", auditAction(a)], ["When", fmtDate(f(a, "timestamp", "created_at"))], ["Actor", auditActor(a)], ["IP address", f(a, "ip_address", "ip")], ["User agent", f(a, "user_agent")],
          ["Resource", [f(a, "resource_type", "entity_type"), f(a, "resource_id", "entity_id")].filter(Boolean).join(" #")], ["Outcome", <StatusBadge value={f(a, "status", "outcome", "result")} />],
          ["Entry hash", f(a, "entry_hash", "hash") && <HashChip full value={f(a, "entry_hash", "hash")} />], ["Previous hash", f(a, "previous_hash", "prev_hash") && <HashChip full value={f(a, "previous_hash", "prev_hash")} />]]} />
        <div className="mt-3"><RawJson data={a} label="Full record" /></div></>)}
    </Modal>
  );
}

/** Calls the backend's audit-integrity check and reports exactly what it says. */
export function AuditVerify() {
  const [busy, setBusy] = useState(false); const [res, setRes] = useState(null); const [err, setErr] = useState(null);
  const run = async () => { setBusy(true); setErr(null); setRes(null); try { setRes((await call(EP.audit.verify)).data); } catch (e) { setErr(e); } finally { setBusy(false); } };
  const verdict = res ? interpretVerification(res) : null;
  return (
    <>
      <button className="btn btn-primary" onClick={run} disabled={busy}><i className="bi bi-shield-check me-2" />{busy ? "Verifying…" : "Verify audit integrity"}</button>
      <Modal open={!!(res || err)} onClose={() => { setRes(null); setErr(null); }} title="Audit integrity verification" footer={<button className="btn btn-ghost" onClick={() => { setRes(null); setErr(null); }}>Close</button>}>
        <FormAlert error={err} />
        {res && (<><div className={`verdict ${verdict} mb-3`}><i className={`bi ${verdict === "pass" ? "bi-patch-check-fill" : verdict === "fail" ? "bi-x-octagon-fill" : "bi-question-octagon-fill"}`} />
          <div><div className="t">{verdict === "pass" ? "Server reports audit chain intact" : verdict === "fail" ? "Server reports audit chain FAILURE" : "Result not recognised"}</div><div className="s">Verdict is taken verbatim from the backend response.</div></div></div>
          <RawJson data={res} label="Raw verification response" /></>)}
      </Modal>
    </>
  );
}

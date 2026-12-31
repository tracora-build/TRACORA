import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { PageHeader, Panel, Tabs, StatusBadge } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState } from "../../components/common/Feedback.jsx";
import DataTable from "../../components/tables/DataTable.jsx";
import CustodyTimeline from "./CustodyTimeline.jsx";
import { evName } from "../evidence/EvidenceTable.jsx";
import { asList, displayName, f, fmtDate } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function CustodyPage() {
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.get("evidence") ? "chain" : "transfers");
  return (
    <>
      <PageHeader eyebrow="Provenance" title="Chain of custody" subtitle="Review custody history and manage evidence transfers. Initiate a transfer from an evidence record." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "transfers", label: "Transfers", icon: "bi-arrow-left-right" }, { id: "chain", label: "Custody history", icon: "bi-link-45deg" }]} />
      {tab === "transfers" ? <Transfers /> : <ChainLookup initial={params.get("evidence") || ""} />}
    </>
  );
}

function Transfers() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useFetch(() => call(EP.transfers.list));
  const [busyId, setBusyId] = useState(null);
  const rows = asList(data, "transfers");

  const act = async (t, kind) => {
    if (!window.confirm(`${kind === "accept" ? "Accept" : "Reject"} custody transfer of evidence ${f(t, "evidence_id", "evidence.id")}? This is recorded permanently.`)) return;
    setBusyId(t.id);
    try { await call(EP.transfers[kind](t.id), { data: {} }); notify.success(`Transfer ${kind === "accept" ? "accepted" : "rejected"}.`); reload(); }
    catch (e) { notify.error(e.message); } finally { setBusyId(null); }
  };

  const cols = [
    { key: "ev", header: "Evidence", render: (t) => <Link to={`/evidence/${f(t, "evidence_id", "evidence.id")}`} className="cell-title">{f(t, "evidence.original_filename", "evidence.filename", "evidence.name") ?? `Evidence #${f(t, "evidence_id", "evidence.id")}`}</Link> },
    { key: "from", header: "From", render: (t) => displayName(f(t, "from_user", "from", "sender") ?? f(t, "from_user_id")) },
    { key: "to", header: "To", render: (t) => displayName(f(t, "to_user", "to", "recipient") ?? f(t, "to_user_id")) },
    { key: "reason", header: "Reason", render: (t) => <span className="text-muted-tc">{f(t, "reason", "notes")}</span> },
    { key: "status", header: "Status", render: (t) => <StatusBadge value={f(t, "status")} /> },
    { key: "date", header: "Requested", render: (t) => fmtDate(f(t, "created_at", "requested_at")) },
    { key: "act", header: "", render: (t) => /pending/i.test(f(t, "status") ?? "") && String(f(t, "from_user_id", "from_user.id", "from.id")) !== String(user?.id) ? (
      <div className="d-flex gap-1"><button className="btn btn-primary btn-sm" disabled={busyId === t.id} onClick={() => act(t, "accept")}>Accept</button><button className="btn btn-danger-soft btn-sm" disabled={busyId === t.id} onClick={() => act(t, "reject")}>Reject</button></div>) : null },
  ];
  return <Panel flush>{loading ? <Loading rows={4} /> : error ? <ErrorState error={error} onRetry={reload} /> :
    <DataTable columns={cols} rows={rows} caption="Custody transfers" empty={<EmptyState icon="bi-arrow-left-right" title="No transfers">Custody transfers you sent or received appear here.</EmptyState>} />}</Panel>;
}

function ChainLookup({ initial }) {
  const [sel, setSel] = useState(initial);
  const ev = useFetch(async () => {
    const caseRes = await call(EP.cases.list, { params: { per_page: 100 } });
    const cases = asList(caseRes.data?.data || caseRes.data, "cases");
    const results = await Promise.all(cases.map((c) => call(EP.evidence.list(c.id), { params: { per_page: 100 } }).catch(() => null)));
    const evidence = results.flatMap((res) => res ? asList(res.data?.data || res.data, "evidence", "evidence_items") : []);
    return { data: { items: evidence } };
  });
  const list = asList(ev.data, "evidence", "evidence_items");
  const [manual, setManual] = useState("");
  const target = sel || "";
  return (
    <div className="row g-3">
      <div className="col-lg-4"><Panel title="Select evidence">
        {ev.error ? <><p className="small text-muted-tc">Evidence list unavailable. Enter an ID:</p><input className="form-control mb-2" aria-label="Evidence ID" value={manual} onChange={(e) => setManual(e.target.value)} /><button className="btn btn-primary btn-sm" onClick={() => setSel(manual.trim())}>Load history</button></> :
          <><label className="form-label" htmlFor="ev-sel">Evidence item</label>
            <select id="ev-sel" className="form-select" value={sel} onChange={(e) => setSel(e.target.value)} disabled={ev.loading}>
              <option value="">{ev.loading ? "Loading…" : "Choose evidence…"}</option>{list.map((e) => <option key={e.id} value={e.id}>{evName(e)}</option>)}</select></>}
      </Panel></div>
      <div className="col-lg-8"><Panel title="Custody history">{target ? <CustodyTimeline key={target} evidenceId={target} /> : <EmptyState icon="bi-link-45deg" title="Select an evidence item" />}</Panel></div>
    </div>
  );
}

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, StatusBadge } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState } from "../../components/common/Feedback.jsx";
import DataTable, { Pager } from "../../components/tables/DataTable.jsx";
import CaseFormModal from "./CaseFormModal.jsx";
import { asList, displayName, f, fmtDate, pageMeta } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function CasesPage() {
  const nav = useNavigate();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, loading, error, reload } = useFetch(() => call(EP.cases.list, { params: { page, ...(status && { status }) } }), [page, status]);
  const rows = asList(data, "cases");
  const meta = pageMeta(data);

  const cols = [
    { key: "title", header: "Case", render: (c) => (<><div className="cell-title">{f(c, "title", "name", "case_number") ?? `Case #${c.id}`}</div><div className="cell-sub mono">{f(c, "case_number", "reference", "id")}</div></>) },
    { key: "status", header: "Status", render: (c) => <StatusBadge value={f(c, "status")} /> },
    { key: "priority", header: "Priority", render: (c) => <StatusBadge value={f(c, "priority")} /> },
    { key: "owner", header: "Lead", render: (c) => displayName(f(c, "owner", "lead", "created_by", "creator")) },
    { key: "created", header: "Opened", render: (c) => fmtDate(f(c, "created_at", "opened_at"), false) },
  ];

  return (
    <>
      <PageHeader eyebrow="Investigations" title="Cases" subtitle="Cases you own or have been invited to. Visibility is determined by the backend."
        actions={<button className="btn btn-primary" onClick={() => setCreating(true)}><i className="bi bi-plus-lg me-2" />New case</button>} />
      <Panel flush>
        {loading ? <Loading label="Loading cases…" rows={5} /> : error ? <ErrorState error={error} onRetry={reload} /> : (
          <>
            <DataTable columns={cols} rows={rows} onRowClick={(c) => nav(`/cases/${c.id}`)} filterPlaceholder="Filter cases on this page…" caption="Cases"
              toolbar={<select className="form-select form-select-sm" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
                <option value="">All statuses</option><option value="open">Open</option><option value="in_progress">In progress</option><option value="closed">Closed</option></select>}
              empty={<EmptyState icon="bi-folder2-open" title="No cases found" action={<button className="btn btn-primary btn-sm" onClick={() => setCreating(true)}>Create the first case</button>}>Cases you create or are invited to will appear here.</EmptyState>} />
            <Pager page={page} onPage={setPage} total={meta?.total} hasMore={meta?.pages ? page < meta.pages : rows.length >= (meta?.perPage || 20) && !!meta} />
          </>
        )}
      </Panel>
      <CaseFormModal open={creating} onClose={() => setCreating(false)} onSaved={(res) => {
        setCreating(false); notify.success("Case created.");
        const id = res?.id ?? res?.case?.id ?? res?.data?.id;
        id ? nav(`/cases/${id}`) : reload();
      }} />
    </>
  );
}

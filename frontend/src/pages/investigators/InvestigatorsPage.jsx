import { useNavigate } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, StatusBadge } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState } from "../../components/common/Feedback.jsx";
import DataTable from "../../components/tables/DataTable.jsx";
import { asList, displayName, f, fmtDate, initials, roleOf } from "../../utils/helpers.js";

export default function InvestigatorsPage() {
  const nav = useNavigate();
  const { data, loading, error, reload } = useFetch(() => call(EP.investigators.list));
  const rows = asList(data, "investigators", "users");
  const cols = [
    { key: "n", header: "Investigator", render: (u) => (<div className="d-flex align-items-center gap-3"><span className="tc-avatar">{initials(displayName(u))}</span><div><div className="cell-title">{displayName(u)}</div><div className="cell-sub">{f(u, "email")}</div></div></div>) },
    { key: "r", header: "Role", render: (u) => <StatusBadge value={roleOf(u)} tone="info" /> },
    { key: "d", header: "Department / unit", render: (u) => f(u, "department", "unit", "organization", "organisation") ?? "—" },
    { key: "s", header: "Status", render: (u) => <StatusBadge value={f(u, "status") ?? (typeof u.is_active === "boolean" ? (u.is_active ? "active" : "disabled") : undefined)} /> },
    { key: "j", header: "Joined", render: (u) => fmtDate(f(u, "created_at"), false) },
  ];
  return (
    <>
      <PageHeader eyebrow="Team" title="Investigators" subtitle="Investigator directory as exposed by the backend." />
      <Panel flush>{loading ? <Loading rows={5} /> : error ? <ErrorState error={error} onRetry={reload} /> :
        <DataTable columns={cols} rows={rows} onRowClick={(u) => nav(`/investigators/${u.user_id || u.id}`)} filterPlaceholder="Filter by name, email, role…" caption="Investigators" empty={<EmptyState icon="bi-people" title="No investigators" />} />}</Panel>
    </>
  );
}

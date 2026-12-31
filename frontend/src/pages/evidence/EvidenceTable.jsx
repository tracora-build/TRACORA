import { useNavigate } from "react-router-dom";
import DataTable from "../../components/tables/DataTable.jsx";
import { EmptyState } from "../../components/common/Feedback.jsx";
import { HashChip, StatusBadge } from "../../components/common/Ui.jsx";
import { displayName, f, fmtBytes, fmtDate } from "../../utils/helpers.js";
import { Link } from "react-router-dom";

export const evName = (e) => f(e, "original_filename", "filename", "file_name", "name", "title") ?? `Evidence #${e.id}`;
export const evHash = (e) => f(e, "sha256", "sha256_hash", "hash", "file_hash", "hash_sha256");

export default function EvidenceTable({ rows, toolbar, caseId }) {
  const nav = useNavigate();
  const cols = [
    { key: "name", header: "Evidence item", render: (e) => (<><div className="cell-title">{evName(e)}</div><div className="cell-sub mono">{f(e, "evidence_number", "id")}</div></>) },
    { key: "hash", header: "SHA-256 (server)", render: (e) => <HashChip value={evHash(e)} label="SHA-256 hash" /> },
    { key: "size", header: "Size", render: (e) => fmtBytes(f(e, "size", "file_size", "size_bytes")) },
    { key: "status", header: "Integrity / status", render: (e) => <StatusBadge value={f(e, "integrity_status", "status")} /> },
    { key: "by", header: "Acquired by", render: (e) => displayName(f(e, "acquired_by", "uploaded_by", "created_by", "owner")) },
    { key: "at", header: "Acquired", render: (e) => fmtDate(f(e, "acquired_at", "created_at", "uploaded_at")) },
  ];
  return (
    <DataTable columns={cols} rows={rows} toolbar={toolbar} onRowClick={(e) => nav(`/evidence/${e.id}`)} filterPlaceholder="Filter by name, hash, status…" caption="Evidence items"
      empty={<EmptyState icon="bi-hdd-stack" title="No evidence items" action={<Link className="btn btn-primary btn-sm" to={caseId ? `/evidence/acquire?case=${caseId}` : "/evidence/acquire"}>Acquire evidence</Link>}>Items appear here once the backend confirms acquisition.</EmptyState>} />
  );
}

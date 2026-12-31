import { useParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, StatusBadge, KeyValue, RawJson } from "../../components/common/Ui.jsx";
import { ErrorState, Loading } from "../../components/common/Feedback.jsx";
import { displayName, f, fmtDate, initials, roleOf } from "../../utils/helpers.js";

export default function InvestigatorProfilePage() {
  const { id } = useParams();
  const { data, loading, error, reload } = useFetch(() => call(EP.investigators.get(id)), [id]);
  if (loading) return <Loading rows={4} />;
  if (error) return <Panel><ErrorState error={error} onRetry={reload} title="Profile unavailable" /></Panel>;
  const u = data.investigator || data.user || (data.data && !Array.isArray(data.data) ? data.data : data);
  return (
    <>
      <PageHeader crumbs={[{ label: "Investigators", to: "/investigators" }, { label: displayName(u) }]} eyebrow="Investigator profile" title={displayName(u)}
        actions={<StatusBadge value={roleOf(u)} tone="info" />} />
      <div className="row g-3">
        <div className="col-lg-7"><Panel title="Profile">
          <div className="d-flex align-items-center gap-3 mb-3"><span className="tc-avatar" style={{ width: 56, height: 56, fontSize: "1.1rem", borderRadius: 14 }}>{initials(displayName(u))}</span><div><div className="h5 mb-0">{displayName(u)}</div><div className="text-muted-tc">{f(u, "email")}</div></div></div>
          <KeyValue items={[["Role", roleOf(u)], ["Department", f(u, "department", "unit")], ["Phone", f(u, "phone")], ["Email verified", typeof u.email_verified === "boolean" ? (u.email_verified ? "Yes" : "No") : f(u, "is_verified")?.toString()], ["MFA", typeof u.mfa_enabled === "boolean" ? (u.mfa_enabled ? "Enabled" : "Not enabled") : undefined], ["Joined", fmtDate(f(u, "created_at"))], ["Last login", fmtDate(f(u, "last_login_at", "last_login"))]]} />
        </Panel></div>
        <div className="col-lg-5"><Panel title="Record"><RawJson data={u} /></Panel></div>
      </div>
    </>
  );
}

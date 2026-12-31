import { Link } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { PageHeader, Panel, Stat, StatusBadge, RawJson } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, EmptyState } from "../../components/common/Feedback.jsx";
import { displayName, f, fmtDate } from "../../utils/helpers.js";

const human = (k) => k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
const LINKS = [
  [/case/i, "/cases"], [/evidence/i, "/evidence"], [/audit|activity/i, "/audit"], [/transfer|custody/i, "/custody"],
];
const linkFor = (k) => (LINKS.find(([re]) => re.test(k)) || [])[1];

/** Renders whatever the dashboard endpoint returns — numbers become metrics, arrays become lists.
 *  Nothing is invented: no data from the server = nothing displayed. */
export default function DashboardPage() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useFetch(() => call(EP.dashboard.summary));
  const summary = data && (data.data && typeof data.data === "object" && !Array.isArray(data.data) ? data.data : data);

  const entries = summary && typeof summary === "object" ? Object.entries(summary) : [];
  const scalars = []; const groups = []; const lists = [];
  entries.forEach(([k, v]) => {
    if (typeof v === "number") scalars.push([k, v]);
    else if (Array.isArray(v)) lists.push([k, v]);
    else if (v && typeof v === "object") {
      const nums = Object.entries(v).filter(([, x]) => typeof x === "number");
      if (nums.length) groups.push([k, nums]);
    }
  });

  return (
    <>
      <PageHeader eyebrow="Command centre" title={`Welcome, ${displayName(user).split(" ")[0]}`}
        subtitle="Live investigation metrics reported by the TRACORA backend."
        actions={<><Link to="/evidence/acquire" className="btn btn-primary"><i className="bi bi-cloud-arrow-up me-2" />Acquire evidence</Link><Link to="/cases" className="btn btn-ghost">Open cases</Link></>} />

      {loading && <Panel><Loading label="Loading dashboard…" rows={4} /></Panel>}
      {error && <Panel><ErrorState error={error} onRetry={reload} title="Dashboard unavailable" /></Panel>}

      {summary && !loading && (
        <>
          {scalars.length > 0 && (
            <div className="row g-3 mb-4">
              {scalars.map(([k, v]) => <div key={k} className="col-6 col-md-4 col-xl-3"><Stat label={human(k)} value={v.toLocaleString()} to={linkFor(k)} /></div>)}
            </div>
          )}
          {groups.map(([k, nums]) => (
            <Panel key={k} title={human(k)} className="mb-4">
              <div className="row g-3">{nums.map(([n, v]) => <div key={n} className="col-6 col-md-3"><Stat label={human(n)} value={v.toLocaleString()} /></div>)}</div>
            </Panel>
          ))}
          <div className="row g-3">
            {lists.map(([k, arr]) => (
              <div key={k} className="col-lg-6">
                <Panel title={human(k)} flush actions={linkFor(k) && <Link to={linkFor(k)} className="small">View all</Link>}>
                  {arr.length === 0 ? <EmptyState icon="bi-check2-circle" title="Nothing here" /> : (
                    <ul className="list-plain">
                      {arr.slice(0, 8).map((it, i) => (
                        <li key={it?.id ?? i} className="list-row">
                          <div className="min-w-0">
                            <div className="cell-title text-truncate">{typeof it === "object" ? String(f(it, "title", "name", "case_number", "action", "event_type", "description", "filename") ?? `Record ${it?.id ?? i + 1}`) : String(it)}</div>
                            <div className="small text-faint">{fmtDate(f(it, "created_at", "timestamp", "updated_at"))}{f(it, "actor", "user", "performed_by") ? ` · ${displayName(f(it, "actor", "user", "performed_by"))}` : ""}</div>
                          </div>
                          {typeof it === "object" && f(it, "status") && <StatusBadge value={f(it, "status")} />}
                        </li>
                      ))}
                    </ul>
                  )}
                </Panel>
              </div>
            ))}
          </div>
          {scalars.length + groups.length + lists.length === 0 && (
            <Panel><EmptyState icon="bi-grid-1x2" title="Dashboard returned no displayable metrics">The endpoint responded, but its structure contains no numeric metrics or lists. Raw response is shown below.</EmptyState></Panel>
          )}
          <div className="mt-4"><RawJson data={summary} label="Raw dashboard response" /></div>
        </>
      )}
    </>
  );
}

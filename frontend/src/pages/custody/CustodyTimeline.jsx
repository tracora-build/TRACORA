import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { ErrorState, Loading, EmptyState } from "../../components/common/Feedback.jsx";
import { HashChip, RawJson, StatusBadge } from "../../components/common/Ui.jsx";
import { asList, displayName, f, fmtDate } from "../../utils/helpers.js";

const ICONS = [[/acqui|creat|ingest/i, "bi-box-arrow-in-down"], [/transfer/i, "bi-arrow-left-right"], [/verif|integrity|hash/i, "bi-patch-check"], [/access|view|download/i, "bi-eye"], [/seal|lock/i, "bi-lock"]];
const iconFor = (a = "") => (ICONS.find(([re]) => re.test(a)) || [])[1] || "bi-record-circle";

/** Chain-of-custody timeline for one evidence item, exactly as returned by the backend. */
export default function CustodyTimeline({ evidenceId }) {
  const { data, loading, error, reload } = useFetch(() => call(EP.custody.chain(evidenceId)), [evidenceId]);
  if (loading) return <Loading label="Loading custody history…" rows={3} />;
  if (error) return <ErrorState error={error} onRetry={reload} title="Custody history unavailable" />;
  const events = asList(data, "events", "chain", "custody", "history");
  if (!events.length) return <EmptyState icon="bi-link-45deg" title="No custody events recorded" />;

  // Structural continuity only: compares reported `previous_hash` with the prior entry's hash when both exist.
  const hashOf = (e) => f(e, "entry_hash", "hash", "event_hash", "current_hash");
  const prevOf = (e) => f(e, "previous_hash", "prev_hash");
  let broken = -1, comparable = 0;
  events.forEach((e, i) => { if (i > 0 && hashOf(events[i - 1]) && prevOf(e)) { comparable++; if (broken < 0 && hashOf(events[i - 1]) !== prevOf(e)) broken = i; } });

  return (
    <>
      {comparable > 0 && (
        <div className={`alert ${broken < 0 ? "alert-info" : "alert-danger"} small mb-3`} role="status">
          <i className={`bi ${broken < 0 ? "bi-link-45deg" : "bi-link-break"} me-2`} />
          {broken < 0 ? `Reported hash links are continuous across ${comparable + 1} entries.` : `Reported hash link is broken at entry #${broken + 1}.`}
          <span className="d-block opacity-75">Structural comparison of fields in the API response — not a cryptographic verification. Use server-side verification for assurance.</span>
        </div>
      )}
      <ol className="chain">
        {events.map((e, i) => {
          const action = String(f(e, "action", "event_type", "type", "event") ?? "event").replace(/_/g, " ");
          return (
            <li className="chain-item" key={e.id ?? i}>
              <span className="chain-node"><i className={`bi ${iconFor(action)}`} aria-hidden="true" /></span>
              <div className="chain-card">
                <div className="d-flex flex-wrap justify-content-between gap-2">
                  <h4>{action}</h4><span className="chain-meta mono">{fmtDate(f(e, "timestamp", "created_at", "occurred_at"))}</span>
                </div>
                <div className="chain-meta mb-1">
                  <i className="bi bi-person me-1" />{displayName(f(e, "actor", "performed_by", "user", "custodian") ?? f(e, "user_name", "actor_name"))}
                  {(f(e, "to_user", "to", "to_custodian") || f(e, "from_user", "from", "from_custodian")) && <> · {f(e, "from_user", "from", "from_custodian") && <>{displayName(f(e, "from_user", "from", "from_custodian"))} <i className="bi bi-arrow-right mx-1" /></>} {f(e, "to_user", "to", "to_custodian") && displayName(f(e, "to_user", "to", "to_custodian"))}</>}
                  {f(e, "status") && <span className="ms-2"><StatusBadge value={f(e, "status")} /></span>}
                </div>
                {f(e, "notes", "reason", "details") && typeof f(e, "notes", "reason", "details") === "string" && <div className="small">{f(e, "notes", "reason", "details")}</div>}
                {(hashOf(e) || prevOf(e)) && <div className="d-flex flex-wrap gap-2 mt-2">{hashOf(e) && <HashChip value={hashOf(e)} label="entry hash" />}{prevOf(e) && <span className="small text-faint align-self-center">prev</span>}{prevOf(e) && <HashChip value={prevOf(e)} label="previous hash" />}</div>}
              </div>
            </li>
          );
        })}
      </ol>
      <div className="mt-3"><RawJson data={data} label="Raw custody response" /></div>
    </>
  );
}

import { useState } from "react";
import { useParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, StatusBadge, KeyValue, HashChip, RawJson } from "../../components/common/Ui.jsx";
import { ErrorState, Loading, FormAlert } from "../../components/common/Feedback.jsx";
import Modal from "../../components/common/Modal.jsx";
import CustodyTimeline from "../custody/CustodyTimeline.jsx";
import TransferModal from "../custody/TransferModal.jsx";
import { evName, evHash } from "./EvidenceTable.jsx";
import { displayName, f, fmtBytes, fmtDate, interpretVerification, saveBlob } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

export default function EvidenceDetailPage() {
  const { id } = useParams();
  const { data, loading, error, reload } = useFetch(() => call(EP.evidence.get(id)), [id]);
  const [verifying, setVerifying] = useState(false);
  const [vResult, setVResult] = useState(null); const [vError, setVError] = useState(null);
  const [transfer, setTransfer] = useState(false);
  const [confirmDl, setConfirmDl] = useState(false); const [dlBusy, setDlBusy] = useState(false);
  const [custodyKey, setCustodyKey] = useState(0);

  const ev = data && (data.evidence || (data.data && !Array.isArray(data.data) ? data.data : data));
  if (loading) return <Loading label="Loading evidence…" rows={4} />;
  if (error) return <Panel><ErrorState error={error} onRetry={reload} title="Evidence unavailable" /></Panel>;

  const verify = async () => {
    setVerifying(true); setVError(null); setVResult(null);
    try { const res = await call(EP.evidence.verify(id)); setVResult(res.data); setCustodyKey((k) => k + 1); }
    catch (e) { setVError(e); } finally { setVerifying(false); }
  };
  const download = async () => {
    setDlBusy(true);
    try {
      const res = await call(EP.evidence.download(id));
      const payload = res.data?.data || res.data;
      const url = payload?.download_url || payload?.url || payload?.signed_url;
      if (!url) throw new Error("The backend did not return a signed download URL.");
      window.open(url, "_blank", "noopener,noreferrer");
      notify.success("Signed download opened.");
      setConfirmDl(false);
      setCustodyKey((k) => k + 1);
    }
    catch (e) { notify.error(e.message); } finally { setDlBusy(false); }
  };

  const verdict = vResult ? interpretVerification(vResult) : null;
  return (
    <>
      <PageHeader crumbs={[{ label: "Evidence", to: "/evidence" }, { label: evName(ev) }]} eyebrow={`Evidence ${f(ev, "evidence_number", "id") ?? id}`} title={evName(ev)}
        actions={<><StatusBadge value={f(ev, "integrity_status", "status")} />
          <button className="btn btn-ghost" onClick={() => setTransfer(true)}><i className="bi bi-arrow-left-right me-2" />Transfer</button>
          <button className="btn btn-ghost" onClick={() => setConfirmDl(true)}><i className="bi bi-download me-2" />Download</button>
          <button className="btn btn-primary" onClick={verify} disabled={verifying}><i className="bi bi-patch-check me-2" />{verifying ? "Verifying…" : "Verify integrity"}</button></>} />
      <div className="row g-3">
        <div className="col-xl-7">
          <Panel title="Evidence metadata">
            <KeyValue items={[
              ["SHA-256 (recorded)", <HashChip full value={evHash(ev)} label="SHA-256 hash" />], ["File name", evName(ev)], ["Size", fmtBytes(f(ev, "size", "file_size", "size_bytes"))],
              ["MIME type", f(ev, "mime_type", "content_type")], ["Case", f(ev, "case_id", "case.id")], ["Description", f(ev, "description")], ["Source", f(ev, "source")],
              ["Acquired by", displayName(f(ev, "acquired_by", "uploaded_by", "created_by"))], ["Acquired", fmtDate(f(ev, "acquired_at", "created_at", "uploaded_at"))],
              ["Last verified", fmtDate(f(ev, "last_verified_at", "verified_at"))]]} />
            <div className="mt-3"><RawJson data={ev} /></div>
          </Panel>
          {(vResult || vError) && (
            <div className="mt-3">
              <FormAlert error={vError} />
              {vResult && (<>
                <div className={`verdict ${verdict}`} role="status"><i className={`bi ${verdict === "pass" ? "bi-patch-check-fill" : verdict === "fail" ? "bi-x-octagon-fill" : "bi-question-octagon-fill"}`} aria-hidden="true" />
                  <div><div className="t">{verdict === "pass" ? "Server reports integrity VERIFIED" : verdict === "fail" ? "Server reports integrity FAILURE" : "Verification response not recognised"}</div>
                    <div className="s">{verdict === "unknown" ? "The backend returned a result this UI cannot classify. No verdict is assumed — read the raw response." : `Result returned by the backend at ${fmtDate(new Date())}.`}</div></div></div>
                <div className="mt-2"><RawJson data={vResult} label="Raw verification response" /></div></>)}
            </div>
          )}
        </div>
        <div className="col-xl-5"><Panel title="Chain of custody"><CustodyTimeline key={custodyKey} evidenceId={id} /></Panel></div>
      </div>

      <TransferModal open={transfer} evidenceId={id} onClose={() => setTransfer(false)} onDone={() => { setTransfer(false); setCustodyKey((k) => k + 1); }} />
      <Modal open={confirmDl} onClose={() => setConfirmDl(false)} title="Access evidence file"
        footer={<><button className="btn btn-ghost" onClick={() => setConfirmDl(false)}>Cancel</button><button className="btn btn-primary" disabled={dlBusy} onClick={download}>{dlBusy ? "Downloading…" : "Download file"}</button></>}>
        <p className="mb-2">You are about to download <strong>{evName(ev)}</strong>.</p>
        <p className="small text-muted-tc mb-0">Evidence access is subject to backend authorisation and may be recorded in the audit trail / chain of custody. Handle the file in an isolated environment and never execute it.</p>
      </Modal>
    </>
  );
}

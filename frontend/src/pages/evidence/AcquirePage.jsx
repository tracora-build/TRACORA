import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel, HashChip, KeyValue, RawJson } from "../../components/common/Ui.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { Field, fieldError } from "../../components/forms/Field.jsx";
import { asList, f, fmtBytes, sha256File, MAX_LOCAL_HASH_BYTES } from "../../utils/helpers.js";
import { evHash } from "./EvidenceTable.jsx";
import { notify } from "../../scripts/toast.js";

/**
 * Evidence acquisition.
 *  1. The file's SHA-256 is computed locally in the browser (Web Crypto) for comparison only.
 *  2. The file is uploaded as multipart/form-data. The local hash is NOT sent and is never
 *     substituted for the server's hash.
 *  3. Success is reported ONLY after the backend returns a 2xx. The server's hash is then
 *     compared with the local digest and any mismatch is displayed, not hidden.
 */
export default function AcquirePage() {
  const [params] = useSearchParams();
  const cases = useFetch(() => call(EP.cases.list, { params: { per_page: 100 } }));
  const caseList = asList(cases.data, "cases");
  const inputRef = useRef(null);

  const [caseId, setCaseId] = useState(params.get("case") || "");
  const [file, setFile] = useState(null);
  const [localHash, setLocalHash] = useState({ state: "idle", value: "", msg: "" });
  const [meta, setMeta] = useState({ description: "", source: "", notes: "" });
  const [local, setLocal] = useState({});
  const [error, setError] = useState(null);
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const pick = async (fl) => {
    if (!fl) return;
    setFile(fl); setResult(null); setError(null); setProgress(0);
    if (fl.size > MAX_LOCAL_HASH_BYTES) { setLocalHash({ state: "skipped", value: "", msg: `File exceeds ${fmtBytes(MAX_LOCAL_HASH_BYTES)}; local pre-hash skipped (browser memory limit).` }); return; }
    setLocalHash({ state: "working", value: "", msg: "" });
    try { setLocalHash({ state: "done", value: await sha256File(fl), msg: "" }); }
    catch (e) { setLocalHash({ state: "error", value: "", msg: e.message }); }
  };

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!caseId) errs.case = "Select the case this evidence belongs to.";
    if (!file) errs.file = "Choose a file to acquire.";
    if (file && file.size === 0) errs.file = "The selected file is empty.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;

    const fd = new FormData();
    fd.append("file", file, file.name);
    fd.append("description", meta.description.trim());
    fd.append("source_device", meta.source.trim());
    fd.append("notes", meta.notes.trim());
    setBusy(true); setProgress(0);
    try {
      const res = await call(EP.acquisition.upload(caseId), { data: fd, config: { timeout: 0, onUploadProgress: (p) => p.total && setProgress(Math.round((p.loaded / p.total) * 100)) } });
      const rec = res.data?.evidence || res.data?.data || res.data;
      setResult(rec);
      notify.success("Backend confirmed the evidence acquisition.");
    } catch (err) { setError(err); } finally { setBusy(false); }
  };

  const reset = () => { setFile(null); setResult(null); setLocalHash({ state: "idle", value: "", msg: "" }); setProgress(0); setMeta({ description: "", source: "", notes: "" }); if (inputRef.current) inputRef.current.value = ""; };

  if (result) {
    const serverHash = evHash(result)?.toLowerCase();
    const cmp = !localHash.value ? "none" : !serverHash ? "nohash" : serverHash === localHash.value ? "match" : "mismatch";
    return (
      <>
        <PageHeader eyebrow="Acquisition complete" title="Evidence acquired" subtitle="The backend returned a success response for this upload." />
        <div className="row g-3">
          <div className="col-lg-7"><Panel title="Server record">
            <KeyValue items={[["Evidence ID", f(result, "id", "evidence_id")], ["File", file?.name], ["Size (local)", fmtBytes(file?.size)], ["SHA-256 (server)", <HashChip full value={evHash(result)} />], ["SHA-256 (local, pre-upload)", <HashChip full value={localHash.value} />]]} />
            <div className="mt-3"><RawJson data={result} label="Raw acquisition response" /></div>
          </Panel></div>
          <div className="col-lg-5">
            <div className={`verdict ${cmp === "match" ? "pass" : cmp === "mismatch" ? "fail" : "unknown"} mb-3`} role="status">
              <i className={`bi ${cmp === "match" ? "bi-patch-check-fill" : cmp === "mismatch" ? "bi-x-octagon-fill" : "bi-question-octagon-fill"}`} aria-hidden="true" />
              <div><div className="t">{{ match: "Local and server hashes match", mismatch: "HASH MISMATCH", nohash: "No server hash in response", none: "No local hash available" }[cmp]}</div>
                <div className="s">{{ match: "The digest computed in your browser equals the digest recorded by the server.", mismatch: "The server-recorded SHA-256 differs from the file you selected. Do not rely on this item — escalate and re-acquire.", nohash: "The response did not include a recognisable SHA-256 field; open the evidence record and run server verification.", none: "Local pre-hash was skipped or failed, so no comparison was possible." }[cmp]}</div></div>
            </div>
            <div className="d-flex flex-wrap gap-2">
              {f(result, "id", "evidence_id") != null && <Link className="btn btn-primary" to={`/evidence/${f(result, "id", "evidence_id")}`}>Open evidence record</Link>}
              <button className="btn btn-ghost" onClick={reset}>Acquire another</button>
            </div>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader crumbs={[{ label: "Evidence", to: "/evidence" }, { label: "Acquire" }]} eyebrow="Acquisition" title="Acquire evidence"
        subtitle="Upload a file into a case. The server computes and records the authoritative hash and starts the chain of custody." />
      <form onSubmit={submit} noValidate>
        <FormAlert error={error} />
        <div className="row g-3">
          <div className="col-lg-7">
            <Panel title="1 · Evidence file">
              <label className="dropzone" htmlFor="ev-file" onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files?.[0]); }} onDragOver={(e) => e.preventDefault()}>
                <i className="bi bi-cloud-arrow-up" aria-hidden="true" />
                <div className="mt-2 fw-semibold text-light">{file ? file.name : "Drop a file here or click to browse"}</div>
                <div className="small text-faint">{file ? `${fmtBytes(file.size)} · ${file.type || "unknown type"}` : "Files are only hashed and uploaded — never opened or executed."}</div>
                <input id="ev-file" ref={inputRef} type="file" className="visually-hidden" onChange={(e) => pick(e.target.files?.[0])} aria-describedby="ev-file-err" />
              </label>
              {local.file && <div id="ev-file-err" className="text-danger small mt-2">{local.file}</div>}
              {file && (
                <div className="mt-3">
                  <div className="form-label mb-1">Local SHA-256 (browser pre-check)</div>
                  {localHash.state === "working" && <div className="small text-muted-tc"><span className="spinner-tc me-2" style={{ width: 14, height: 14 }} />Computing…</div>}
                  {localHash.state === "done" && <HashChip full value={localHash.value} label="local SHA-256" />}
                  {(localHash.state === "skipped" || localHash.state === "error") && <div className="small text-warning">{localHash.msg}</div>}
                  <div className="form-text">For comparison only. The server's hash is the record of truth.</div>
                </div>
              )}
            </Panel>
          </div>
          <div className="col-lg-5">
            <Panel title="2 · Case & metadata">
              {cases.error ? (
                <Field label="Case ID" value={caseId} onChange={(e) => setCaseId(e.target.value)} error={local.case} hint="Case list unavailable — enter the case ID manually." required />
              ) : (
                <Field as="select" label="Case" value={caseId} onChange={(e) => setCaseId(e.target.value)} error={local.case || fieldError(error, "case_id")} disabled={cases.loading} required>
                  <option value="">{cases.loading ? "Loading cases…" : "Select a case…"}</option>
                  {caseList.map((c) => <option key={c.id} value={c.id}>{f(c, "title", "name", "case_number") ?? `Case #${c.id}`}</option>)}
                </Field>
              )}
              <Field as="textarea" rows={3} label="Description" value={meta.description} onChange={(e) => setMeta({ ...meta, description: e.target.value })} error={fieldError(error, "description")} />
              <Field label="Source / origin" value={meta.source} onChange={(e) => setMeta({ ...meta, source: e.target.value })} hint="Device, seizure location or acquisition tool." error={fieldError(error, "source")} />
              <Field as="textarea" rows={2} label="Handling notes" value={meta.notes} onChange={(e) => setMeta({ ...meta, notes: e.target.value })} error={fieldError(error, "notes")} />
            </Panel>
          </div>
        </div>
        <div className="panel mt-3 p-3 d-flex flex-wrap align-items-center gap-3">
          <div className="flex-grow-1" style={{ minWidth: 220 }}>
            {busy ? (<><div className="progress" role="progressbar" aria-valuenow={progress} aria-valuemin="0" aria-valuemax="100" aria-label="Upload progress"><div className="progress-bar" style={{ width: `${progress}%` }} /></div>
              <div className="small text-muted-tc mt-1">{progress < 100 ? `Uploading… ${progress}%` : "Upload sent — waiting for the server to hash and record the evidence…"}</div></>)
              : <span className="small text-muted-tc">Nothing is recorded as acquired until the backend confirms it.</span>}
          </div>
          <Link to="/evidence" className="btn btn-ghost">Cancel</Link>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Acquiring…" : "Acquire evidence"}</button>
        </div>
      </form>
    </>
  );
}

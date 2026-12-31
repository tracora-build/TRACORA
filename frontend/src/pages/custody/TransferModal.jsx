import { useEffect, useState } from "react";
import Modal from "../../components/common/Modal.jsx";
import { Field, fieldError } from "../../components/forms/Field.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { asList, displayName, f } from "../../utils/helpers.js";
import { notify } from "../../scripts/toast.js";

/** Initiate a custody transfer for an evidence item. */
export default function TransferModal({ open, onClose, evidenceId, onDone }) {
  const inv = useFetch(() => call(EP.investigators.list), [open], { enabled: open });
  const people = asList(inv.data, "investigators", "users");
  const [to, setTo] = useState(""); const [reason, setReason] = useState("");
  const [local, setLocal] = useState({}); const [error, setError] = useState(null); const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) { setTo(""); setReason(""); setLocal({}); setError(null); } }, [open]);

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (!to) errs.to = "Choose the receiving investigator.";
    if (reason.trim().length < 5) errs.reason = "Provide a reason (min. 5 characters) for the custody record.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await call(EP.transfers.create(evidenceId), { data: { to_user_id: to, reason: reason.trim() } });
      notify.success("Transfer request submitted."); onDone?.();
    } catch (err) { setError(err); } finally { setBusy(false); }
  };

  return (
    <Modal open={open} onClose={onClose} title="Transfer custody"
      footer={<><button className="btn btn-ghost" onClick={onClose}>Cancel</button><button form="transfer-form" className="btn btn-primary" disabled={busy}>{busy ? "Submitting…" : "Submit transfer"}</button></>}>
      <form id="transfer-form" onSubmit={submit} noValidate>
        <FormAlert error={error} />
        <div className="alert alert-info small">Transfers are written to the chain of custody and cannot be edited afterwards.</div>
        {inv.error ? <Field label="Recipient user ID" value={to} onChange={(e) => setTo(e.target.value)} error={local.to} hint="Investigator list unavailable — enter the ID manually." />
          : <Field as="select" label="Receiving investigator" value={to} onChange={(e) => setTo(e.target.value)} error={local.to || fieldError(error, "to_user_id")} disabled={inv.loading} required>
            <option value="">{inv.loading ? "Loading…" : "Select an investigator…"}</option>
            {people.map((p) => <option key={p.user_id || p.id} value={p.user_id || p.id}>{displayName(p)}{f(p, "email") ? ` — ${p.email}` : ""}</option>)}
          </Field>}
        <Field as="textarea" rows={3} label="Reason for transfer" value={reason} onChange={(e) => setReason(e.target.value)} error={local.reason || fieldError(error, "reason")} required />
      </form>
    </Modal>
  );
}

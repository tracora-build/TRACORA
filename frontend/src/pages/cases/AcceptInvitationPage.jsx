import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { PageHeader, Panel } from "../../components/common/Ui.jsx";
import { Field } from "../../components/forms/Field.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { notify } from "../../scripts/toast.js";

export default function AcceptInvitationPage() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [invitationId, setInvitationId] = useState(params.get("id") || params.get("invitation") || "");
  const [error, setError] = useState(null); const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(null);
    try { await call(EP.cases.acceptInvitation(invitationId.trim())); notify.success("Invitation accepted."); nav("/cases"); }
    catch (err) { setError(err); } finally { setBusy(false); }
  };
  return (
    <>
      <PageHeader eyebrow="Collaboration" title="Accept case invitation" subtitle="Paste the invitation token you received to join the case." />
      <div className="col-lg-6 p-0"><Panel><form onSubmit={submit}><FormAlert error={error} />
        <Field label="Invitation ID" value={invitationId} onChange={(e) => setInvitationId(e.target.value)} required />
        <div className="d-flex gap-2"><button className="btn btn-primary" disabled={busy || !invitationId.trim()}>{busy ? "Accepting…" : "Accept invitation"}</button><Link to="/cases" className="btn btn-ghost">Cancel</Link></div>
      </form></Panel></div>
    </>
  );
}

import { useEffect, useState } from "react";
import Modal from "../../components/common/Modal.jsx";
import { Field, fieldError } from "../../components/forms/Field.jsx";
import { FormAlert } from "../../components/common/Feedback.jsx";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { f } from "../../utils/helpers.js";

/** Create (no `existing`) or update a case. */
export default function CaseFormModal({ open, onClose, onSaved, existing }) {
  const [form, setForm] = useState({ title: "", description: "", status: "" });
  const [local, setLocal] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setForm({ title: f(existing, "title", "name") || "", description: existing?.description || "", status: existing?.status || "" });
      setLocal({}); setError(null);
    }
  }, [open, existing]);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (form.title.trim().length < 3) errs.title = "Title must be at least 3 characters.";
    setLocal(errs); setError(null);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const payload = { title: form.title.trim(), description: form.description.trim() };
      if (existing && form.status) payload.status = form.status;
      const res = await call(existing ? EP.cases.update(existing.id) : EP.cases.create, { data: payload });
      onSaved(res.data);
    } catch (err) { setError(err); } finally { setBusy(false); }
  };

  return (
    <Modal open={open} onClose={onClose} title={existing ? "Edit case" : "Open a new case"}
      footer={<><button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button><button form="case-form" className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : existing ? "Save changes" : "Create case"}</button></>}>
      <form id="case-form" onSubmit={submit} noValidate>
        <FormAlert error={error} />
        <Field label="Case title" value={form.title} onChange={set("title")} error={local.title || fieldError(error, "title", "name")} maxLength={200} required />
        <Field as="textarea" rows={4} label="Description" value={form.description} onChange={set("description")} error={fieldError(error, "description")} hint="Scope, background, and objectives of the investigation." />
        {existing && (
          <>
            <Field label="Status" list="case-status-opts" value={form.status} onChange={set("status")} hint="Use a status value accepted by the backend." error={fieldError(error, "status")} />
            <datalist id="case-status-opts"><option value="open" /><option value="in_progress" /><option value="closed" /></datalist>
          </>
        )}
      </form>
    </Modal>
  );
}

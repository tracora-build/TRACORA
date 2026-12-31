import { useState } from "react";
import { Link } from "react-router-dom";
import { call } from "../../services/api.js";
import { EP } from "../../services/endpoints.js";
import { useFetch } from "../../hooks/useFetch.js";
import { PageHeader, Panel } from "../../components/common/Ui.jsx";
import { ErrorState, Loading } from "../../components/common/Feedback.jsx";
import { Pager } from "../../components/tables/DataTable.jsx";
import EvidenceTable from "./EvidenceTable.jsx";
import { asList, pageMeta } from "../../utils/helpers.js";

export default function EvidencePage() {
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useFetch(async () => {
    const caseRes = await call(EP.cases.list, { params: { per_page: 100 } });
    const envelope = caseRes.data?.data || caseRes.data;
    const cases = asList(envelope, "cases");
    const evidenceResponses = await Promise.all(cases.map((c) =>
      call(EP.evidence.list(c.id), { params: { page } }).catch(() => null)));
    const rows = evidenceResponses.flatMap((res) => {
      if (!res) return [];
      return asList(res.data?.data || res.data, "evidence", "evidence_items");
    });
    return { data: { items: rows, pagination: { page, per_page: 100, total: rows.length, pages: 1 } } };
  }, [page]);
  const rows = asList(data, "evidence", "evidence_items");
  const meta = pageMeta(data);
  return (
    <>
      <PageHeader eyebrow="Evidence vault" title="Evidence" subtitle="Hashes shown are those recorded by the server at acquisition. Integrity is only confirmed by running server-side verification."
        actions={<Link to="/evidence/acquire" className="btn btn-primary"><i className="bi bi-cloud-arrow-up me-2" />Acquire evidence</Link>} />
      <Panel flush>
        {loading ? <Loading label="Loading evidence…" rows={5} /> : error ? <ErrorState error={error} onRetry={reload} /> : (
          <><EvidenceTable rows={rows} /><Pager page={page} onPage={setPage} total={meta?.total} hasMore={meta?.pages ? page < meta.pages : false} /></>
        )}
      </Panel>
    </>
  );
}

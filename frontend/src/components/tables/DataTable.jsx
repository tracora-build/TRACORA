import { useId } from "react";
import { EmptyState } from "../common/Feedback.jsx";

/**
 * Presentational table. Row filtering is performed by vanilla JS (scripts/ui.js)
 * via `data-table-filter`, which toggles the `hidden` attribute on [data-row] rows.
 */
export default function DataTable({ columns, rows, onRowClick, rowKey = (r, i) => r.id ?? i, filter = true, filterPlaceholder = "Filter rows…", toolbar, empty, caption }) {
  const id = "t" + useId().replace(/:/g, "");
  const counterId = `${id}-count`;
  return (
    <div>
      {(filter || toolbar) && (
        <div className="tc-toolbar">
          {filter && (
            <div className="tc-search">
              <i className="bi bi-search" aria-hidden="true" />
              <input type="search" className="form-control form-control-sm" placeholder={filterPlaceholder} aria-label="Filter rows on this page"
                data-table-filter={`#${id}`} data-filter-count={`#${counterId}`} />
            </div>
          )}
          <span id={counterId} className="small text-faint" aria-live="polite" />
          <div className="ms-auto d-flex gap-2 flex-wrap">{toolbar}</div>
        </div>
      )}
      {rows.length === 0 ? (empty || <EmptyState title="No records" />) : (
        <div className="tc-table-wrap">
          <table className="tc-table" id={id}>
            {caption && <caption className="visually-hidden">{caption}</caption>}
            <thead><tr>{columns.map((c) => <th key={c.key} scope="col" style={c.width ? { width: c.width } : undefined}>{c.header}</th>)}</tr></thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={rowKey(row, i)} data-row className={onRowClick ? "is-clickable" : ""}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={onRowClick ? (e) => { if (e.key === "Enter") onRowClick(row); } : undefined}
                  tabIndex={onRowClick ? 0 : undefined}>
                  {columns.map((c) => <td key={c.key}>{c.render ? c.render(row) : row[c.key]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function Pager({ page, onPage, hasMore, total }) {
  if (page <= 1 && !hasMore) return total != null ? <div className="px-3 py-2 small text-faint border-top" style={{ borderColor: "var(--tc-line)" }}>{total} total</div> : null;
  return (
    <div className="d-flex align-items-center justify-content-between px-3 py-2 border-top" style={{ borderColor: "var(--tc-line)" }}>
      <span className="small text-faint">Page {page}{total != null ? ` · ${total} total` : ""}</span>
      <div className="btn-group">
        <button className="btn btn-ghost btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}><i className="bi bi-chevron-left" /> Prev</button>
        <button className="btn btn-ghost btn-sm" disabled={!hasMore} onClick={() => onPage(page + 1)}>Next <i className="bi bi-chevron-right" /></button>
      </div>
    </div>
  );
}

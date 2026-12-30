import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";

export default function AuditLogPage() {
  const [filters, setFilters] = useState({ action: "", object_type: "", actor_id: "", date_from: "", date_to: "" });
  const [result, setResult] = useState({ count: 0, page: 1, results: [] });
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/audit/events/")
      .then(setResult)
      .catch((requestError) => setError(requestError.message));
  }, []);

  async function load(page = 1) {
    const query = new URLSearchParams({ page: String(page), page_size: "25" });
    Object.entries(filters).forEach(([key, value]) => {
      if (value) query.set(key, value);
    });
    try {
      setError("");
      setResult(await api(`/api/audit/events/?${query.toString()}`));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="file"
        eyebrow="Administration"
        title="Audit log"
        description="Search the append-only history of account and HRIS changes."
      />
      {error && <p className="error-message" role="alert">{error}</p>}
      <form className="panel grid gap-4 sm:grid-cols-2 xl:grid-cols-6" onSubmit={(event) => { event.preventDefault(); load(1); }}>
        <label className="field-label">Action contains<input className="field-input" value={filters.action} onChange={(event) => setFilters({ ...filters, action: event.target.value })} /></label>
        <label className="field-label">Record type contains<input className="field-input" value={filters.object_type} onChange={(event) => setFilters({ ...filters, object_type: event.target.value })} /></label>
        <label className="field-label">Actor ID<input className="field-input" inputMode="numeric" value={filters.actor_id} onChange={(event) => setFilters({ ...filters, actor_id: event.target.value })} /></label>
        <label className="field-label">From date<input className="field-input" type="date" value={filters.date_from} onChange={(event) => setFilters({ ...filters, date_from: event.target.value })} /></label>
        <label className="field-label">To date<input className="field-input" type="date" value={filters.date_to} onChange={(event) => setFilters({ ...filters, date_to: event.target.value })} /></label>
        <button className="button-primary self-end" type="submit">Apply filters</button>
      </form>
      <section className="panel">
        <p className="text-sm text-slate-600">{result.count} matching audit events</p>
        <div className="mt-3 space-y-3">
          {result.results.map((event) => (
            <article className="list-card" key={event.id}>
              <div className="flex flex-wrap justify-between gap-2">
                <h3 className="font-semibold">{event.action}</h3>
                <time className="text-sm text-slate-500">{new Date(event.created_at).toLocaleString()}</time>
              </div>
              <p className="mt-1 text-sm text-slate-700">{event.actor} · {event.object_type} #{event.object_id}</p>
              <details className="mt-2 text-sm"><summary className="cursor-pointer font-medium">Change details</summary><pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded bg-tint p-3">{JSON.stringify(event.details, null, 2)}</pre></details>
            </article>
          ))}
          {result.results.length === 0 && <p className="py-4 text-slate-600">No events match these filters.</p>}
        </div>
        <div className="mt-4 flex gap-2">
          <button className="button-small" type="button" disabled={result.page <= 1} onClick={() => load(result.page - 1)}>Previous</button>
          <button className="button-small" type="button" disabled={result.page * result.page_size >= result.count} onClick={() => load(result.page + 1)}>Next</button>
        </div>
      </section>
    </div>
  );
}

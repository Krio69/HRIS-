import { useEffect, useState } from "react";
import { api } from "../api.js";
import PresenceStatus from "../components/PresenceStatus.jsx";
import { formatDuration, formatPresenceDate, formatPresenceTime } from "../components/presenceFormat.js";
import PageHeader from "../components/PageHeader.jsx";
import StatCard from "../components/StatCard.jsx";

const REFRESH_INTERVAL = 30000;

const views = [
  { id: "online", label: "Online now", empty: "Nobody matching these filters is online." },
  { id: "checked_out", label: "Recently checked out", empty: "No check-outs match these filters." },
  { id: "all", label: "Full history", empty: "No check-ins match these filters." },
];

const employeeTypes = [
  ["intern", "Intern"],
  ["elucidator", "Elucidator"],
  ["employee", "Employee"],
];

const emptyFilters = { search: "", department: "", employee_type: "", date: "" };

export default function OnlineUsersPage() {
  const [view, setView] = useState("online");
  const [filters, setFilters] = useState(emptyFilters);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams({ status: view, page: String(page) });
    Object.entries(filters).forEach(([name, value]) => {
      if (value.trim()) query.set(name, value.trim());
    });

    async function load() {
      try {
        const result = await api(`/api/presence/sessions/?${query}`);
        if (!active) return;
        setData(result);
        setError("");
      } catch (requestError) {
        if (active) setError(requestError.message);
      } finally {
        if (active) setLoading(false);
      }
    }

    setLoading(true);
    // A short pause keeps typing in the search box from sending a request per key.
    const start = setTimeout(load, filters.search ? 300 : 0);
    const timer = setInterval(load, REFRESH_INTERVAL);
    return () => {
      active = false;
      clearTimeout(start);
      clearInterval(timer);
    };
  }, [view, filters, page, refresh]);

  function changeFilter(name, value) {
    setFilters((current) => ({ ...current, [name]: value }));
    setPage(1);
  }

  const currentView = views.find((item) => item.id === view);
  const pageCount = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1;

  return (
    <div className="space-y-6">
      <PageHeader
        icon="activity"
        eyebrow="Employee presence"
        title="Online Users"
        description="Refreshes every 30 seconds. Times are in Nepal time and are separate from official attendance."
      >
        <button className="button-secondary" type="button" onClick={() => setRefresh((value) => value + 1)}>
          Refresh now
        </button>
      </PageHeader>

      <section className="grid gap-4 sm:grid-cols-2" aria-label="Presence summary">
        <StatCard label="Online now" value={data ? data.summary.online : "—"} icon="activity" tone="success" />
        <StatCard label="Checked out today" value={data ? data.summary.checked_out_today : "—"} icon="clock" tone="accent" />
      </section>

      <section className="panel space-y-4">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Presence view">
          {views.map((item) => (
            <button
              className={`presence-tab ${view === item.id ? "presence-tab-active" : ""}`}
              type="button"
              aria-pressed={view === item.id}
              key={item.id}
              onClick={() => {
                setView(item.id);
                setPage(1);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <label className="field-label">
            Name or username
            <input
              className="field-input"
              type="search"
              value={filters.search}
              onChange={(event) => changeFilter("search", event.target.value)}
            />
          </label>
          <label className="field-label">
            Department
            <select
              className="field-input"
              value={filters.department}
              onChange={(event) => changeFilter("department", event.target.value)}
            >
              <option value="">All departments</option>
              {data?.departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
          <label className="field-label">
            Employee type
            <select
              className="field-input"
              value={filters.employee_type}
              onChange={(event) => changeFilter("employee_type", event.target.value)}
            >
              <option value="">All types</option>
              {employeeTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="field-label">
            Check-in date
            <input
              className="field-input"
              type="date"
              value={filters.date}
              onChange={(event) => changeFilter("date", event.target.value)}
            />
          </label>
        </div>
        {Object.values(filters).some(Boolean) && (
          <button
            className="button-small"
            type="button"
            onClick={() => {
              setFilters(emptyFilters);
              setPage(1);
            }}
          >
            Clear filters
          </button>
        )}

        {error && <p className="error-message" role="alert">{error}</p>}
        {!data && loading && (
          <div className="space-y-3" role="status">
            <span className="sr-only">Loading employee presence…</span>
            {[0, 1, 2].map((item) => <div className="loading-skeleton h-10" key={item} />)}
          </div>
        )}
        {data && (
          <div className={`overflow-x-auto ${loading ? "opacity-60" : ""}`} aria-busy={loading}>
            <table className="data-table w-full min-w-[900px] text-left text-sm">
              <caption className="sr-only">{currentView.label}</caption>
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Employee</th>
                  <th className="py-2 pr-3">Department</th>
                  <th className="py-2 pr-3">Designation</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Check-in</th>
                  <th className="py-2 pr-3">Check-out</th>
                  <th className="py-2">Duration</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((row) => (
                  <tr className="border-b border-slate-100 align-top" key={row.id}>
                    <td className="py-3 pr-3">
                      <span className="flex items-center gap-3">
                        <span className={`person-avatar ${row.is_online ? "person-avatar-online" : ""}`} aria-hidden="true">
                          {row.name.slice(0, 1).toUpperCase()}
                        </span>
                        <span>
                          <span className="block font-semibold">{row.name}</span>
                          <span className="block text-slate-500">
                            {row.username}{row.employee_id ? ` · ID ${row.employee_id}` : ""}
                          </span>
                        </span>
                      </span>
                    </td>
                    <td className="py-3 pr-3">{row.department || "—"}</td>
                    <td className="py-3 pr-3">{row.designation || "—"}</td>
                    <td className="py-3 pr-3"><PresenceStatus online={row.is_online} /></td>
                    <td className="py-3 pr-3">
                      <span className="block">{formatPresenceTime(row.checked_in_at)}</span>
                      <span className="block text-slate-500">{formatPresenceDate(row.checked_in_at)}</span>
                    </td>
                    <td className="py-3 pr-3">
                      {row.checked_out_at ? (
                        <>
                          <span className="block">{formatPresenceTime(row.checked_out_at)}</span>
                          <span className="block text-slate-500">{formatPresenceDate(row.checked_out_at)}</span>
                        </>
                      ) : "—"}
                    </td>
                    <td className="py-3">{formatDuration(row.duration_seconds)}</td>
                  </tr>
                ))}
                {data.results.length === 0 && (
                  <tr><td className="py-6 text-center text-slate-500" colSpan="7">{currentView.empty}</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        {data && pageCount > 1 && (
          <div className="flex flex-wrap items-center gap-3">
            <button className="button-small" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span className="text-sm text-slate-600">Page {page} of {pageCount}</span>
            <button className="button-small" type="button" disabled={page >= pageCount} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        )}
      </section>
    </div>
  );
}

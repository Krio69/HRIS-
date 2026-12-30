import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import StatCard from "../components/StatCard.jsx";
import Skeleton from "../components/Skeleton.jsx";
import { confirmAction } from "../components/dialogs.js";

const statuses = [
  ["present", "Present"],
  ["absent", "Absent"],
  ["half_day", "Half Day"],
  ["sick_leave", "Sick Leave"],
  ["full_day_leave", "Full-day Leave"],
  ["holiday", "Holiday"],
  ["weekend", "Weekend"],
];

function dateOffset(value, days) {
  const date = new Date(`${value}T12:00:00`);
  date.setDate(date.getDate() + days);
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

function savedValues(row) {
  return row.attendance || {
    status: row.status || "",
    check_in: "",
    check_out: "",
    remarks: "",
  };
}

function hasChanges(row) {
  if (!row.status) return false;
  if (!row.saved) return Boolean(row.dirty);
  const original = row.attendance;
  return row.status !== original.status
    || row.check_in !== (original.check_in || "")
    || row.check_out !== (original.check_out || "")
    || row.remarks !== (original.remarks || "");
}

export default function DailyAttendancePage() {
  const [attendanceDate, setAttendanceDate] = useState(() => {
    const now = new Date();
    return [
      now.getFullYear(),
      String(now.getMonth() + 1).padStart(2, "0"),
      String(now.getDate()).padStart(2, "0"),
    ].join("-");
  });
  const [rows, setRows] = useState([]);
  const [selected, setSelected] = useState([]);
  const [search, setSearch] = useState("");
  const [department, setDepartment] = useState("");
  const [employeeType, setEmployeeType] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [reason, setReason] = useState("");
  const [history, setHistory] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api(`/api/attendance/daily/?date=${attendanceDate}`)
      .then((result) => {
        if (!active) return;
        setRows(result.employees.map((employee) => {
          const saved = employee.attendance;
          return {
            ...employee,
            saved: Boolean(saved),
            status: employee.status || "",
            check_in: saved?.check_in || "",
            check_out: saved?.check_out || "",
            remarks: saved?.remarks || "",
          };
        }));
        setSelected([]);
        setHistory({});
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [attendanceDate, refresh]);

  const departments = useMemo(
    () => [...new Set(rows.map((row) => row.department).filter(Boolean))].sort(),
    [rows],
  );
  const visibleRows = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();
    return rows.filter((row) => {
      const matchesSearch = !normalizedSearch
        || `${row.name} ${row.username} ${row.department} ${row.designation}`.toLowerCase().includes(normalizedSearch);
      const matchesDepartment = !department || row.department === department;
      const matchesType = !employeeType || row.employee_type === employeeType;
      const matchesStatus = !statusFilter
        || (statusFilter === "not_recorded" ? !row.status : row.status === statusFilter);
      return matchesSearch && matchesDepartment && matchesType && matchesStatus;
    });
  }, [rows, search, department, employeeType, statusFilter]);
  const changedRows = rows.filter(hasChanges);
  const summary = useMemo(() => {
    const result = { total: rows.length, saved: 0, notRecorded: 0 };
    for (const [status] of statuses) result[status] = 0;
    for (const row of rows) {
      if (row.saved) result.saved += 1;
      if (!row.status) result.notRecorded += 1;
      else result[row.status] = (result[row.status] || 0) + 1;
    }
    return result;
  }, [rows]);

  function updateRow(employeeId, changes) {
    setRows((current) => current.map((row) => (
    row.id === employeeId ? { ...row, ...changes, dirty: true } : row
    )));
  }

  function stageStatus(employeeIds, status) {
    setRows((current) => current.map((row) => (
      employeeIds.includes(row.id) && row.is_working_day && !row.approved_leave
        ? { ...row, status, dirty: true }
        : row
    )));
  }

  async function markAllPresent() {
    const confirmed = await confirmAction({
      title: "Mark everyone present?",
      message: "This stages Present for all eligible employees on this date. Nothing is saved until you choose Save attendance.",
      confirmLabel: "Mark present",
    });
    if (!confirmed) return;
    stageStatus(rows.map((row) => row.id), "present");
  }

  async function markSelected(status) {
    const targets = rows.filter((row) => selected.includes(row.id) && row.is_working_day && !row.approved_leave);
    if (!targets.length) return;
    const label = statuses.find(([key]) => key === status)?.[1];
    const confirmed = await confirmAction({
      title: `Mark selected as ${label}?`,
      message: `This stages ${label} for ${targets.length} selected employee(s). Nothing is saved until you choose Save attendance.`,
      confirmLabel: `Mark ${label}`,
    });
    if (!confirmed) return;
    stageStatus(targets.map((row) => row.id), status);
  }

  async function saveAttendance() {
    if (!changedRows.length) return;
    if (changedRows.some((row) => row.saved) && !reason.trim()) {
      setError("Enter a reason before correcting saved attendance.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await api("/api/attendance/daily/bulk/", {
        method: "POST",
        body: JSON.stringify({
          attendance_date: attendanceDate,
          records: changedRows.map((row) => ({
            employee_id: row.id,
            status: row.status,
            check_in: row.check_in || null,
            check_out: row.check_out || null,
            remarks: row.remarks,
            reason: reason.trim(),
          })),
        }),
        successToast: "Daily attendance saved and monthly summaries recalculated.",
      });
      setReason("");
      setRefresh((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function showHistory(row) {
    if (!row.attendance?.id) return;
    try {
      const result = await api(`/api/attendance/daily/${row.attendance.id}/history/`);
      setHistory((current) => ({ ...current, [row.id]: result }));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="calendar-check"
        eyebrow="Human Resources · Attendance"
        title="Daily Attendance"
        description="Record attendance for the selected date. Saved changes are audited and update monthly summaries."
      />

      {error && <p className="error-message" role="alert">{error}</p>}

      <section className="panel grid gap-3 sm:grid-cols-[auto_1fr_auto] sm:items-end">
        <div className="flex items-center gap-2">
          <button className="button-small" type="button" aria-label="Previous day" onClick={() => setAttendanceDate((value) => dateOffset(value, -1))}>‹ Previous</button>
          <button className="button-small" type="button" aria-label="Next day" onClick={() => setAttendanceDate((value) => dateOffset(value, 1))}>Next ›</button>
        </div>
        <label className="field-label">
          Attendance date
          <input className="field-input" type="date" value={attendanceDate} onChange={(event) => setAttendanceDate(event.target.value)} />
        </label>
        <p className="text-sm text-slate-500">{summary.saved} saved · {changedRows.length} unsaved changes</p>
      </section>

      <section className="grid gap-3 grid-cols-2 sm:grid-cols-3 xl:grid-cols-5" aria-label="Daily attendance summary">
        {[
          ["Employees", summary.total, "users", "navy"],
          ["Present", summary.present, "check", "success"],
          ["Absent", summary.absent, "close", "danger"],
          ["Leave", summary.sick_leave + summary.full_day_leave, "sun", "accent"],
          ["Not recorded", summary.notRecorded, "alert", "warning"],
        ].map(([label, value, icon, tone]) => (
          <StatCard key={label} label={label} value={value} icon={icon} tone={tone} />
        ))}
      </section>

      <section className="panel space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <label className="field-label">
            Search employees
            <input className="field-input" type="search" placeholder="Name, ID, or username" value={search} onChange={(event) => setSearch(event.target.value)} />
          </label>
          <label className="field-label">
            Department
            <select className="field-input" value={department} onChange={(event) => setDepartment(event.target.value)}>
              <option value="">All departments</option>
              {departments.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
          <label className="field-label">
            Employee type
            <select className="field-input" value={employeeType} onChange={(event) => setEmployeeType(event.target.value)}>
              <option value="">All types</option>
              <option value="employee">Employee</option>
              <option value="intern">Intern</option>
              <option value="elucidator">Elucidator</option>
            </select>
          </label>
          <label className="field-label">
            Attendance status
            <select className="field-input" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="">All statuses</option>
              <option value="not_recorded">Not recorded</option>
              {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          <button className="button-small" type="button" onClick={markAllPresent} disabled={loading || rows.length === 0}>Mark all eligible Present</button>
          <button className="button-small" type="button" onClick={() => markSelected("present")} disabled={!selected.length}>Selected Present</button>
          <button className="button-small" type="button" onClick={() => markSelected("absent")} disabled={!selected.length}>Selected Absent</button>
        </div>

        <div className="overflow-x-auto">
          {loading ? (
            <Skeleton className="py-4" label="Loading attendance…" rows={5} />
          ) : visibleRows.length === 0 ? (
            <p className="py-8 text-center text-slate-500">No eligible employees match these filters.</p>
          ) : (
            <table className="data-table w-full min-w-[1100px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-3 pr-3"><span className="sr-only">Select</span></th>
                  <th className="py-3 pr-3">Employee</th>
                  <th className="py-3 pr-3">Department / designation</th>
                  <th className="py-3 pr-3">Type</th>
                  <th className="py-3 pr-3">Status</th>
                  <th className="py-3 pr-3">Check-in</th>
                  <th className="py-3 pr-3">Check-out</th>
                  <th className="py-3 pr-3">Hours</th>
                  <th className="py-3 pr-3">Remarks</th>
                  <th className="py-3">History</th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => {
                  const changed = hasChanges(row);
                  const hours = row.check_in && row.check_out
                    ? Math.max(0, (new Date(`1970-01-01T${row.check_out}`) - new Date(`1970-01-01T${row.check_in}`)) / 3600000).toFixed(2)
                    : row.attendance?.working_hours || "0.00";
                  return (
                    <tr className={`border-b border-slate-100 align-top ${changed ? "bg-warning-soft" : ""}`} key={row.id}>
                      <td className="py-3 pr-3">
                        <input
                          aria-label={`Select ${row.name}`}
                          type="checkbox"
                          checked={selected.includes(row.id)}
                          onChange={(event) => setSelected((current) => event.target.checked
                            ? [...current, row.id]
                            : current.filter((id) => id !== row.id))}
                        />
                      </td>
                      <td className="py-3 pr-3">
                        <span className="block font-semibold">{row.name}</span>
                        <span className="text-xs text-slate-500">{row.username}{row.saved ? " · Saved" : ""}</span>
                        {changed && <span className="mt-1 block text-xs font-semibold text-warning">Unsaved change</span>}
                      </td>
                      <td className="py-3 pr-3">{row.department || "—"}<span className="block text-xs text-slate-500">{row.designation || "—"}</span></td>
                      <td className="py-3 pr-3">{row.employee_type || "—"}</td>
                      <td className="py-3 pr-3">
                        {row.status ? (
                          <StatusBadge status={row.status}>
                            {statuses.find(([value]) => value === row.status)?.[1] || row.status}
                          </StatusBadge>
                        ) : <span className="text-slate-500">Not recorded</span>}
                        {row.approved_leave && <span className="mt-1 block text-xs text-accent">Approved leave</span>}
                        {row.saved && !row.approved_leave && (
                          <select
                            className="field-input mt-2 min-w-32"
                            aria-label={`Status for ${row.name}`}
                            value={row.status}
                            onChange={(event) => {
                              const nextStatus = event.target.value;
                              updateRow(row.id, {
                                status: nextStatus,
                                ...(["present", "half_day"].includes(nextStatus) ? {} : { check_in: "", check_out: "" }),
                              });
                            }}
                          >
                            {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                          </select>
                        )}
                        {!row.saved && row.is_working_day && !row.approved_leave && (
                          <select
                            className="field-input mt-2 min-w-32"
                            aria-label={`Status for ${row.name}`}
                            value={row.status}
                            onChange={(event) => {
                              const nextStatus = event.target.value;
                              updateRow(row.id, {
                                status: nextStatus,
                                ...(["present", "half_day"].includes(nextStatus) ? {} : { check_in: "", check_out: "" }),
                              });
                            }}
                          >
                            <option value="">Choose status</option>
                            {statuses.filter(([value]) => !["holiday", "weekend"].includes(value)).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                          </select>
                        )}
                      </td>
                      <td className="py-3 pr-3">
                        <input className="field-input min-w-28" type="time" aria-label={`Check-in for ${row.name}`} value={row.check_in} onChange={(event) => updateRow(row.id, { check_in: event.target.value })} disabled={!row.is_working_day || row.approved_leave || !["present", "half_day"].includes(row.status)} />
                      </td>
                      <td className="py-3 pr-3">
                        <input className="field-input min-w-28" type="time" aria-label={`Check-out for ${row.name}`} value={row.check_out} onChange={(event) => updateRow(row.id, { check_out: event.target.value })} disabled={!row.is_working_day || row.approved_leave || !["present", "half_day"].includes(row.status)} />
                      </td>
                      <td className="py-3 pr-3">{hours}</td>
                      <td className="py-3 pr-3">
                        <input className="field-input min-w-36" aria-label={`Remarks for ${row.name}`} value={row.remarks} onChange={(event) => updateRow(row.id, { remarks: event.target.value })} disabled={!row.is_working_day || row.approved_leave} />
                      </td>
                      <td className="py-3">
                        {row.attendance?.id && (
                          <button className="button-small" type="button" onClick={() => showHistory(row)}>View</button>
                        )}
                        {history[row.id] && (
                          <ol className="mt-2 min-w-48 space-y-1 text-xs text-slate-600">
                            {history[row.id].map((entry) => (
                              <li key={entry.id}>
                                {entry.previous_status || "New"} → {entry.new_status} · {entry.changed_by_name}
                                {entry.reason && <span className="block">{entry.reason}</span>}
                              </li>
                            ))}
                          </ol>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      {rows.some((row) => row.saved && hasChanges(row)) && (
        <label className="field-label">
          Reason for correcting saved attendance
          <input className="field-input" maxLength="500" value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500">{changedRows.length} changes ready to save</p>
        <button className="button-primary" type="button" disabled={saving || loading || changedRows.length === 0} onClick={saveAttendance}>
          {saving ? "Saving…" : "Save attendance"}
        </button>
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

const emptyValues = {
  full_day_leave: "0",
  half_day_leave: "0",
  sick_leave: "0",
  total_working_days: "",
  total_working_hours: "0",
};

export default function AttendancePage({ canManage = false }) {
  const [options, setOptions] = useState({ employees: [], months: [] });
  const [employeeId, setEmployeeId] = useState("");
  const [monthId, setMonthId] = useState("");
  const [records, setRecords] = useState([]);
  const [monthlySummary, setMonthlySummary] = useState(null);
  const [values, setValues] = useState(emptyValues);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/attendance/options/")
      .then((result) => {
        setOptions(result);
        if (result.employees.length) setEmployeeId(String(result.employees[0].id));
        if (result.months.length) setMonthId(String(result.months[0].id));
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!employeeId || !monthId) return;
    setError("");
    Promise.all([
      api(`/api/attendance/records/?employee_id=${employeeId}&calendar_month_id=${monthId}`),
      api(`/api/attendance/monthly-summary/?employee_id=${employeeId}&calendar_month_id=${monthId}`),
    ])
      .then(([versions, summary]) => {
        setRecords(versions);
        setMonthlySummary(summary);
      })
      .catch((requestError) => setError(requestError.message));
  }, [employeeId, monthId, refresh]);

  const latest = useMemo(
    () => records.reduce((current, record) => (
      !current || record.revision > current.revision ? record : current
    ), null),
    [records],
  );

  useEffect(() => {
    setValues(latest ? {
      full_day_leave: latest.full_day_leave,
      half_day_leave: latest.half_day_leave,
      sick_leave: latest.sick_leave,
      total_working_days: latest.total_working_days,
      total_working_hours: latest.total_working_hours,
    } : emptyValues);
  }, [latest]);

  async function saveAttendance(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/attendance/records/", {
        method: "POST",
        successToast: "Attendance saved as a new version.",
        body: JSON.stringify({
          employee_id: Number(employeeId),
          calendar_month_id: Number(monthId),
          ...values,
        }),
      });
      setRefresh((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="calendar-check"
        eyebrow="Human Resources"
        title="Monthly attendance"
        description={canManage
            ? "Attendance corrections are saved as new versions. Daily records update monthly summaries automatically."
            : "View monthly summaries and daily history for employees in your authorized scope."}
      />

      {error && <p className="error-message" role="alert">{error}</p>}

      <section className="panel grid gap-4 sm:grid-cols-2">
        <label className="field-label">
          Employee
          <select className="field-input" value={employeeId} onChange={(event) => setEmployeeId(event.target.value)}>
            {options.employees.map((employee) => (
              <option key={employee.id} value={employee.id}>
                {employee.name}{employee.is_active ? "" : " (inactive)"}
              </option>
            ))}
          </select>
        </label>
        <label className="field-label">
          Nepali month
          <select className="field-input" value={monthId} onChange={(event) => setMonthId(event.target.value)}>
            {options.months.map((month) => (
              <option key={month.id} value={month.id}>{month.name} {month.bs_year}</option>
            ))}
          </select>
        </label>
      </section>

      {options.employees.length === 0 && (
        <p className="panel text-slate-600">There are no employee profiles available in your attendance scope.</p>
      )}

      {employeeId && monthId && (
        <>
          {canManage && <form className="panel space-y-4" onSubmit={saveAttendance}>
            <h3 className="text-lg font-semibold">Attendance and leave</h3>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <label className="field-label">
                Full-day leave (days)
                <input className="field-input" type="number" min="0" step="0.5" required value={values.full_day_leave} onChange={(event) => setValues({ ...values, full_day_leave: event.target.value })} />
              </label>
              <label className="field-label">
                Half-day leave (instances)
                <input className="field-input" type="number" min="0" step="0.5" required value={values.half_day_leave} onChange={(event) => setValues({ ...values, half_day_leave: event.target.value })} />
              </label>
              <label className="field-label">
                Sick leave (days)
                <input className="field-input" type="number" min="0" step="0.5" required value={values.sick_leave} onChange={(event) => setValues({ ...values, sick_leave: event.target.value })} />
              </label>
              <label className="field-label">
                Total working days
                <input className="field-input" type="number" min="0.01" step="0.01" required value={values.total_working_days} onChange={(event) => setValues({ ...values, total_working_days: event.target.value })} />
              </label>
              <label className="field-label">
                Total working hours
                <input className="field-input" type="number" min="0" step="0.01" required value={values.total_working_hours} onChange={(event) => setValues({ ...values, total_working_hours: event.target.value })} />
              </label>
              <div className="info-tile text-sm">
                <span className="block font-semibold text-slate-700">Present days (derived)</span>
                <span>{latest ? latest.present_days : "Shown after the first attendance entry"}</span>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button className="button-primary" type="submit" disabled={busy || !employeeId || !monthId}>
                {busy ? "Saving…" : "Save attendance"}
              </button>
              {latest && <span className="text-sm text-slate-500">Current version: {latest.revision}</span>}
            </div>
          </form>}

          <section className="panel space-y-4">
            <div>
              <h3 className="text-lg font-semibold">Monthly summary</h3>
              <p className="text-sm text-slate-500">
                {monthlySummary?.employee.name} · {monthlySummary?.calendar_month.name} {monthlySummary?.calendar_month.bs_year}
              </p>
            </div>
            {monthlySummary?.summary ? (
              <>
                <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  {[
                    ["Working days", monthlySummary.summary.total_working_days],
                    ["Present days", monthlySummary.summary.present_days],
                    ["Absent days", monthlySummary.summary.absent_days],
                    ["Half days", monthlySummary.summary.half_days],
                    ["Full-day leave", monthlySummary.summary.full_day_leave],
                    ["Sick leave", monthlySummary.summary.sick_leave],
                    ["Working hours", monthlySummary.summary.total_working_hours],
                    ["Attendance", `${monthlySummary.summary.attendance_percentage}%`],
                  ].map(([label, value]) => (
                    <div className="info-tile" key={label}>
                      <dt className="text-sm text-slate-500">{label}</dt>
                      <dd className="mt-1 font-semibold">{value}</dd>
                    </div>
                  ))}
                </dl>
                <p className="text-xs text-slate-500">
                  Calculated from {monthlySummary.summary.source === "daily" ? "daily attendance" : "the saved monthly record"}.
                </p>
              </>
            ) : (
              <p className="text-sm text-slate-500">No monthly attendance summary is available yet.</p>
            )}
            <div className="overflow-x-auto">
              <h4 className="mb-2 font-semibold">Daily attendance history</h4>
              <table className="data-table w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Check-in</th>
                    <th className="py-2 pr-3">Check-out</th>
                    <th className="py-2 pr-3">Hours</th>
                    <th className="py-2">Remarks</th>
                  </tr>
                </thead>
                <tbody>
                  {monthlySummary?.daily_records.map((daily) => (
                    <tr className="border-b border-slate-100" key={daily.id}>
                      <td className="py-2 pr-3">{daily.attendance_date}</td>
                      <td className="py-2 pr-3"><StatusBadge status={daily.status} /></td>
                      <td className="py-2 pr-3">{daily.check_in || "—"}</td>
                      <td className="py-2 pr-3">{daily.check_out || "—"}</td>
                      <td className="py-2 pr-3">{daily.working_hours}</td>
                      <td className="py-2">{daily.remarks || "—"}</td>
                    </tr>
                  ))}
                  {monthlySummary?.daily_records.length === 0 && (
                    <tr><td className="py-3 text-slate-500" colSpan="6">No daily records for this month.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <h3 className="text-lg font-semibold">Attendance history</h3>
            <ol className="mt-3 space-y-3">
              {records.slice().sort((left, right) => right.revision - left.revision).map((record) => (
                <li className="rounded-lg border border-slate-200 p-3" key={record.id}>
                  <p className="font-semibold">Version {record.revision} · {record.recorded_at.slice(0, 10)}</p>
                  <p className="mt-1 text-sm text-slate-600">
                    Present {record.present_days} of {record.total_working_days} days · {record.total_working_hours} hours
                  </p>
                  <p className="mt-1 text-sm text-slate-600">
                    Full leave {record.full_day_leave}, half-day leave {record.half_day_leave}, sick leave {record.sick_leave}
                  </p>
                </li>
              ))}
              {records.length === 0 && <li className="text-sm text-slate-500">No attendance has been entered for this employee and month.</li>}
            </ol>
          </section>
        </>
      )}
    </div>
  );
}

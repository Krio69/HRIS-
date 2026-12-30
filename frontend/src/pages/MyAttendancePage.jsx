import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

export default function MyAttendancePage() {
  const [options, setOptions] = useState({ employees: [], months: [] });
  const [records, setRecords] = useState([]);
  const [employeeId, setEmployeeId] = useState("");
  const [monthId, setMonthId] = useState("");
  const [monthlySummary, setMonthlySummary] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api("/api/attendance/options/"),
      api("/api/attendance/records/"),
    ])
      .then(([available, history]) => {
        setOptions(available);
        setRecords(history);
        if (available.employees.length) setEmployeeId(String(available.employees[0].id));
        if (available.months.length) setMonthId(String(available.months[0].id));
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!employeeId || !monthId) return;
    api(`/api/attendance/monthly-summary/?employee_id=${employeeId}&calendar_month_id=${monthId}`)
      .then(setMonthlySummary)
      .catch((requestError) => setError(requestError.message));
  }, [employeeId, monthId]);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="calendar-check"
        eyebrow="Employee workspace"
        title="My Attendance"
        description="Read-only attendance history entered by Human Resources."
      />
      {error && <p className="error-message" role="alert">{error}</p>}
      <section className="panel space-y-4">
        <label className="field-label max-w-sm">
          Nepali month
          <select className="field-input" value={monthId} onChange={(event) => setMonthId(event.target.value)}>
            {options.months.map((month) => (
              <option key={month.id} value={month.id}>{month.name} {month.bs_year}</option>
            ))}
          </select>
        </label>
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
            <div className="overflow-x-auto">
              <h3 className="mb-2 font-semibold">Daily attendance for this month</h3>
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
                  {monthlySummary.daily_records.map((daily) => (
                    <tr className="border-b border-slate-100" key={daily.id}>
                      <td className="py-2 pr-3">{daily.attendance_date}</td>
                      <td className="py-2 pr-3"><StatusBadge status={daily.status} /></td>
                      <td className="py-2 pr-3">{daily.check_in || "—"}</td>
                      <td className="py-2 pr-3">{daily.check_out || "—"}</td>
                      <td className="py-2 pr-3">{daily.working_hours}</td>
                      <td className="py-2">{daily.remarks || "—"}</td>
                    </tr>
                  ))}
                  {monthlySummary.daily_records.length === 0 && (
                    <tr><td className="py-3 text-slate-500" colSpan="6">No daily attendance has been recorded for this month.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        ) : monthId ? (
          <p className="text-sm text-slate-500">There is no monthly attendance summary for this month.</p>
        ) : (
          <p className="text-sm text-slate-500">No Nepali months are available.</p>
        )}
      </section>
      <section className="panel">
        <h3 className="text-lg font-semibold">Monthly records</h3>
        <div className="mt-4 grid gap-3">
          {records.map((record) => (
            <article className="list-card" key={record.id}>
              <div className="flex flex-wrap justify-between gap-2">
                <h4 className="font-semibold">{record.calendar_month.name} {record.calendar_month.bs_year}</h4>
                <StatusBadge tone="accent">Version {record.revision}</StatusBadge>
              </div>
              <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
                <div><dt className="text-slate-500">Present days</dt><dd className="font-semibold">{record.present_days}</dd></div>
                <div><dt className="text-slate-500">Working days</dt><dd className="font-semibold">{record.total_working_days}</dd></div>
                <div><dt className="text-slate-500">Working hours</dt><dd className="font-semibold">{record.total_working_hours}</dd></div>
              </dl>
            </article>
          ))}
          {records.length === 0 && !error && (
            <p className="text-sm text-slate-500">No attendance records have been entered yet.</p>
          )}
        </div>
      </section>
    </div>
  );
}

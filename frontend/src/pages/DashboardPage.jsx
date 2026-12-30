import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import StatCard from "../components/StatCard.jsx";
import Skeleton from "../components/Skeleton.jsx";

const gradeColors = ["#15803d", "#0f766e", "#d97706", "#c2413b"];

function ChartPanel({ title, children }) {
  return (
    <section className="panel min-w-0">
      <h3 className="font-semibold">{title}</h3>
      <div className="mt-3 h-64" role="img" aria-label={title}>{children}</div>
    </section>
  );
}

export default function DashboardPage({ children }) {
  const [data, setData] = useState(null);
  const [timeliness, setTimeliness] = useState([]);
  const [employeeId, setEmployeeId] = useState("");
  const [year, setYear] = useState("");
  const [monthId, setMonthId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/reporting/dashboard/")
      .then((result) => {
        setData(result);
        const options = result.export_options;
        if (options?.employees?.length) setEmployeeId(String(options.employees[0].id));
        if (options?.years?.length) setYear(String(options.years[0]));
        if (options?.current_month_id) setMonthId(String(options.current_month_id));
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!data?.supervisor) return;
    api("/api/reporting/timeliness/")
      .then((result) => setTimeliness(result.tasks))
      .catch((requestError) => setError(requestError.message));
  }, [data]);

  if (error) {
    return <div className="space-y-6"><p className="error-message" role="alert">{error}</p>{children}</div>;
  }
  if (!data) return <Skeleton className="panel" label="Loading dashboards…" rows={5} />;

  const exportOptions = data.export_options;
  const selectedEmployee = employeeId ? `&employee_id=${employeeId}` : "";
  const gradeData = data.admin?.grade_distribution || [];

  return (
    <div className="space-y-6">
      <PageHeader
        icon="dashboard"
        eyebrow="Work insights"
        title="Dashboard"
      />

      {children}

      {data.employee && (
        <section className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <StatCard label="Tasks planned this week" value={data.employee.week_status.planned} icon="list" tone="navy" />
            <StatCard
              label="Tasks approved this week"
              value={data.employee.week_status.approved}
              icon="check"
              tone="success"
              percent={data.employee.week_status.planned
                ? (data.employee.week_status.approved / data.employee.week_status.planned) * 100
                : 0}
            />
            <StatCard label="Reviews waiting for a supervisor" value={data.employee.pending_reviews} icon="clock" tone="warning" />
          </div>
          <ChartPanel title={`Final monthly score trend · BS ${data.employee.bs_year}`}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.employee.monthly_trend} margin={{ left: 4, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} />
                <Tooltip />
                <Line type="monotone" dataKey="score" name="Final score" stroke="#0f766e" strokeWidth={3} dot={{ r: 4, fill: "#0f766e" }} connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </ChartPanel>
        </section>
      )}

      {data.supervisor && (
        <section className="space-y-4">
          <div>
            <h3 className="section-title">Supervisor team · {data.supervisor.month?.name || "Current month"}</h3>
            <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {data.supervisor.team_cards.map((item) => (
                <article className="panel" key={item.employee_id}>
                  <h4 className="font-semibold">{item.name}</h4>
                  <p className="mt-1 text-sm text-slate-600">{item.department || "No department"}</p>
                  <p className="mt-3 text-sm">Evaluation: <StatusBadge status={item.evaluation_status} /></p>
                  <p className="text-sm">Tasks awaiting review: {item.pending_reviews}</p>
                  {item.score !== null && <p className="text-sm">Final score: {item.score.toFixed(2)}</p>}
                </article>
              ))}
              {data.supervisor.team_cards.length === 0 && <p className="panel text-slate-600">No currently assigned employees.</p>}
            </div>
          </div>

          <ChartPanel title="Team tasks awaiting review">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.supervisor.team_cards} margin={{ left: 0, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="pending_reviews" name="Waiting for review" fill="#d97706" radius={[6, 6, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          </ChartPanel>

          <section className="panel">
            <h3 className="font-semibold">Month-end checklist</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="data-table w-full min-w-[640px] text-left text-sm">
                <thead><tr className="border-b text-slate-600"><th className="p-2">Employee</th><th className="p-2">Attendance</th><th className="p-2">Pending task reviews</th><th className="p-2">Evaluation</th></tr></thead>
                <tbody>
                  {data.supervisor.month_end_checklist.map((row) => (
                    <tr className="border-b border-slate-100" key={row.employee_id}>
                      <td className="p-2">{row.name}</td>
                      <td className="p-2"><StatusBadge status={row.attendance_entered ? "entered" : "missing"} /></td>
                      <td className="p-2">{row.pending_task_reviews}</td>
                      <td className="p-2"><StatusBadge status={row.evaluation_final ? "final" : row.evaluation_started ? "in_progress" : "not_started"} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <h3 className="font-semibold">Supervisor timeliness · unreviewed submitted tasks</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="data-table w-full min-w-[600px] text-left text-sm">
                <thead><tr className="border-b text-slate-600"><th className="p-2">Employee</th><th className="p-2">Task</th><th className="p-2">Week</th><th className="p-2">Waiting (days)</th></tr></thead>
                <tbody>
                  {timeliness.map((task) => (
                    <tr className="border-b border-slate-100" key={task.task_id}>
                      <td className="p-2">{task.employee}</td><td className="p-2">{task.description}</td><td className="p-2">{task.week_number}</td><td className="p-2">{task.age_days}</td>
                    </tr>
                  ))}
                  {timeliness.length === 0 && <tr><td className="p-2 text-slate-600" colSpan="4">No tasks are waiting for review.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </section>
      )}

      {data.admin && (
        <section className="space-y-4">
          <h3 className="section-title">Organization overview · {data.admin.month?.name || "Current month"}</h3>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Monthly evaluation completion" value={`${data.admin.completion_rate}%`} percent={data.admin.completion_rate} icon="award" tone="accent" />
            <StatCard label="Task approval rate" value={`${data.admin.approval_rate}%`} percent={data.admin.approval_rate} icon="check" tone="success" />
            <StatCard label="Review backlog" value={data.admin.review_backlog} icon="clock" tone="warning" />
            <StatCard label="Attendance completeness" value={`${data.admin.attendance_completeness}%`} percent={data.admin.attendance_completeness} icon="calendar-check" tone="brand" />
          </div>
          <ChartPanel title="Final monthly grade distribution">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={gradeData} dataKey="count" nameKey="grade" label>
                  {gradeData.map((item, index) => <Cell key={item.grade} fill={gradeColors[index % gradeColors.length]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </ChartPanel>
        </section>
      )}

      {exportOptions && (
        <section className="panel space-y-4">
          <div>
            <p className="eyebrow">Download reports</p>
            <h3 className="mt-1 font-semibold">Excel exports</h3>
          </div>
          {exportOptions.employees.length === 0 ? (
            <p className="text-sm text-slate-600">No employees are currently available in your report scope.</p>
          ) : exportOptions.employees.length > 1 && (
            <label className="field-label">
              Employee
              <select className="field-input" value={employeeId} onChange={(event) => setEmployeeId(event.target.value)}>
                {exportOptions.employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name}</option>)}
              </select>
            </label>
          )}
          {exportOptions.employees.length > 0 && <div className="flex flex-wrap gap-3">
            {exportOptions.months.length > 0 && (
              <>
                <label className="field-label">
                  Month
                  <select className="field-input" value={monthId} onChange={(event) => setMonthId(event.target.value)}>
                    {exportOptions.months.map((month) => <option key={month.id} value={month.id}>{month.name} {month.bs_year}</option>)}
                  </select>
                </label>
                <a className="button-secondary self-end" href={`/api/reporting/export/month/?calendar_month_id=${monthId}${selectedEmployee}`}>
                  Download month (.xlsx)
                </a>
              </>
            )}
            {exportOptions.years.length > 0 && (
              <>
                <label className="field-label">
                  Nepali year
                  <select className="field-input" value={year} onChange={(event) => setYear(event.target.value)}>
                    {exportOptions.years.map((item) => <option key={item} value={item}>{item}</option>)}
                  </select>
                </label>
                <a className="button-secondary self-end" href={`/api/reporting/export/year/?bs_year=${year}${selectedEmployee}`}>
                  Download full year (.xlsx)
                </a>
              </>
            )}
          </div>}
        </section>
      )}
    </div>
  );
}

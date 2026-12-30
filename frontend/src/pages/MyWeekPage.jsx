import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import TaskDetailPanel from "./TaskDetailPanel.jsx";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { confirmAction } from "../components/dialogs.js";

const weekdays = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const statuses = [
  ["no", "No"],
  ["in_progress", "In Progress"],
  ["on_hold", "On Hold"],
  ["postponed", "Postponed to next week/s"],
];
const editableFields = ["description", "completion_day", "submission_status", "considerations", "link", "additional_comments"];

export default function MyWeekPage() {
  const [months, setMonths] = useState([]);
  const [monthId, setMonthId] = useState("");
  const [plan, setPlan] = useState(null);
  const [allWeeklyPlans, setAllWeeklyPlans] = useState([]);
  const [weeks, setWeeks] = useState([]);
  const [weekId, setWeekId] = useState("");
  const [weeklyPlan, setWeeklyPlan] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [newDescription, setNewDescription] = useState("");
  const [weeklyLimit, setWeeklyLimit] = useState(null);
  const [saving, setSaving] = useState({});
  const [error, setError] = useState("");
  const timers = useRef({});
  const pending = useRef({});
  const inFlight = useRef({});

  useEffect(() => {
    api("/api/planning/calendar-months/")
      .then((result) => {
        setMonths(result);
        if (result.length) setMonthId(String(result[0].id));
      })
      .catch((requestError) => setError(requestError.message));
    api("/api/planning/monthly-plans/")
      .then((allPlans) => setAllWeeklyPlans(allPlans.flatMap((item) => item.weekly_plans)))
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    const month = months.find((item) => String(item.id) === monthId);
    if (!month) return;
    setPlan(null);
    setWeeklyPlan(null);
    setTasks([]);
    setWeekId("");
    Promise.all([
      api(`/api/planning/monthly-plans/?calendar_month=${monthId}`),
      api(`/api/planning/calendar-weeks/?bs_year=${month.bs_year}`),
    ])
      .then(([plans, allWeeks]) => {
        const selectedPlan = plans[0] || null;
        const overlappingWeeks = allWeeks.filter((week) => (
          week.end_date >= month.ad_start && week.start_date <= month.ad_end
        ));
        setPlan(selectedPlan);
        setWeeks(overlappingWeeks);
        if (overlappingWeeks.length) {
          const existing = selectedPlan?.weekly_plans.find(
            (item) => item.calendar_week.id === overlappingWeeks[0].id,
          );
          setWeekId(String(existing?.calendar_week.id || overlappingWeeks[0].id));
          setWeeklyPlan(existing || null);
          setWeeklyLimit(overlappingWeeks[0].weekly_task_limit);
        }
      })
      .catch((requestError) => setError(requestError.message));
  }, [monthId, months]);

  useEffect(() => {
    if (!plan || !weekId) return;
    const currentWeek = weeks.find((week) => String(week.id) === weekId);
    const existing = plan.weekly_plans.find((item) => String(item.calendar_week.id) === weekId);
    setWeeklyPlan(existing || null);
    setWeeklyLimit(currentWeek?.weekly_task_limit ?? null);
    setTasks([]);
    if (existing) {
      api(`/api/planning/tasks/?weekly_plan=${existing.id}`)
        .then(setTasks)
        .catch((requestError) => setError(requestError.message));
    }
  }, [plan, weekId, weeks]);

  useEffect(() => () => {
    Object.values(timers.current).forEach(clearTimeout);
  }, []);

  const carryForwardWeeks = useMemo(() => (
    allWeeklyPlans.filter((item) => item.calendar_week.start_date > (
      weeks.find((week) => String(week.id) === weekId)?.start_date || ""
    ))
  ), [allWeeklyPlans, weekId, weeks]);

  function updateTaskLocal(taskId, field, value) {
    setTasks((current) => current.map((task) => (
      task.id === taskId ? { ...task, [field]: value } : task
    )));
    if (!editableFields.includes(field)) return;
    pending.current[taskId] = { ...(pending.current[taskId] || {}), [field]: value };
    setSaving((current) => ({ ...current, [taskId]: "Saving…" }));
    clearTimeout(timers.current[taskId]);
    timers.current[taskId] = setTimeout(() => {
      persistTaskChanges(taskId).catch((requestError) => setError(requestError.message));
    }, 450);
  }

  async function persistTaskChanges(taskId) {
    if (inFlight.current[taskId]) {
      await inFlight.current[taskId];
    }
    const changes = pending.current[taskId] || {};
    if (Object.keys(changes).length === 0) return;
    pending.current[taskId] = {};
    const request = api(`/api/planning/tasks/${taskId}/`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
    inFlight.current[taskId] = request;
    try {
      await request;
      setSaving((current) => ({ ...current, [taskId]: "Saved" }));
    } catch (requestError) {
      pending.current[taskId] = { ...changes, ...(pending.current[taskId] || {}) };
      setSaving((current) => ({ ...current, [taskId]: "Not saved" }));
      throw requestError;
    } finally {
      if (inFlight.current[taskId] === request) delete inFlight.current[taskId];
    }
    if (Object.keys(pending.current[taskId] || {}).length > 0) {
      await persistTaskChanges(taskId);
    }
  }

  function flushTaskSave(taskId) {
    clearTimeout(timers.current[taskId]);
    persistTaskChanges(taskId).catch((requestError) => setError(requestError.message));
  }

  async function createWeeklyPlan() {
    setError("");
    try {
      const created = await api("/api/planning/weekly-plans/", {
        method: "POST",
        body: JSON.stringify({ monthly_plan: plan.id, calendar_week: Number(weekId) }),
        successToast: "Weekly plan created.",
      });
      setPlan((current) => ({
        ...current,
        weekly_plans: [...current.weekly_plans, created],
      }));
      setWeeklyPlan(created);
      setTasks([]);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function createTask(event) {
    event.preventDefault();
    if (!weeklyPlan || !newDescription.trim()) return;
    setError("");
    try {
      const created = await api("/api/planning/tasks/", {
        method: "POST",
        successToast: "Task added to your week.",
        body: JSON.stringify({
          weekly_plan: weeklyPlan.id,
          description: newDescription,
          completion_day: 5,
          submission_status: "no",
        }),
      });
      setTasks((current) => [...current, created]);
      setNewDescription("");
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function submitTask(task) {
    setError("");
    try {
      clearTimeout(timers.current[task.id]);
      await persistTaskChanges(task.id);
      const submitted = await api(`/api/planning/tasks/${task.id}/submit/`, {
        method: "POST",
        body: "{}",
        successToast: "Task submitted for review.",
      });
      setTasks((current) => current.map((item) => item.id === task.id ? submitted : item));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function archiveTask(task) {
    const confirmed = await confirmAction({
      title: "Archive this task?",
      message: "It will remain in the work history.",
      confirmLabel: "Archive task",
      danger: true,
    });
    if (!confirmed) return;
    setError("");
    try {
      await api(`/api/planning/tasks/${task.id}/`, {
        method: "DELETE",
        successToast: "Task archived.",
      });
      setTasks((current) => current.filter((item) => item.id !== task.id));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function refreshTasks() {
    if (weeklyPlan) {
      const result = await api(`/api/planning/tasks/?weekly_plan=${weeklyPlan.id}`);
      setTasks(result);
    }
  }

  const selectedMonth = months.find((month) => String(month.id) === monthId);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="list"
        eyebrow="Employee planning"
        title="My Week"
        description="Edit your task rows. Changes save automatically as drafts."
      />

      <section className="panel grid gap-4 sm:grid-cols-2">
        <label className="field-label">
          Nepali month
          <select className="field-input" value={monthId} onChange={(event) => setMonthId(event.target.value)}>
            {months.map((month) => <option key={month.id} value={month.id}>{month.name} {month.bs_year}</option>)}
          </select>
        </label>
        <label className="field-label">
          Week
          <select className="field-input" value={weekId} onChange={(event) => setWeekId(event.target.value)}>
            {weeks.map((week) => (
              <option key={week.id} value={week.id}>
                Week {week.week_number} · {week.start_date} – {week.end_date}
              </option>
            ))}
          </select>
        </label>
        {selectedMonth && (
          <p className="text-sm text-slate-500 sm:col-span-2">
            {selectedMonth.name} {selectedMonth.bs_year} · {tasks.length} of {weeklyLimit ?? "—"} tasks used
          </p>
        )}
      </section>

      {error && <p className="error-message" role="alert">{error}</p>}

      {!plan && monthId && (
        <section className="panel">
          <p>You need a monthly plan before adding tasks for this month.</p>
          <p className="mt-2 text-sm text-slate-600">Open My Month to create it first.</p>
        </section>
      )}

      {plan && !weeklyPlan && weekId && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Start Week {weeks.find((week) => String(week.id) === weekId)?.week_number}</h3>
          <p className="mt-1 text-slate-600">Create a weekly plan to start adding tasks.</p>
          <button className="button-primary mt-4" type="button" onClick={createWeeklyPlan}>Start weekly plan</button>
        </section>
      )}

      {weeklyPlan && (
        <>
          <section className="panel">
            <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={createTask}>
              <label className="field-label flex-1">
                New task
                <input className="field-input" required value={newDescription} onChange={(event) => setNewDescription(event.target.value)} />
              </label>
              <button className="button-primary" type="submit" disabled={tasks.length >= weeklyLimit}>
                Add task
              </button>
            </form>
            {weeklyLimit !== null && tasks.length >= weeklyLimit && (
              <p className="mt-2 text-sm text-warning">This week's configured task limit has been reached.</p>
            )}
          </section>

          <section className="panel">
            <h3 className="text-lg font-semibold">Weekly task sheet</h3>
            <div className="mt-4 overflow-x-auto">
              <table className="data-table w-full min-w-[1050px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="p-2">Task</th>
                    <th className="p-2">Day</th>
                    <th className="p-2">Status</th>
                    <th className="p-2">Considerations</th>
                    <th className="p-2">Link</th>
                    <th className="p-2">Comments</th>
                    <th className="p-2">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {tasks.map((task) => (
                    <tr key={task.id}>
                      <td className="p-2">
                        <input
                          aria-label={`Task ${task.id} description`}
                          className="field-input min-w-48"
                          disabled={task.is_locked}
                          value={task.description}
                          onChange={(event) => updateTaskLocal(task.id, "description", event.target.value)}
                          onBlur={() => flushTaskSave(task.id)}
                        />
                        <button className="mt-1 text-left text-xs font-semibold text-brand underline" type="button" onClick={() => setSelectedTaskId(task.id)}>
                          Details · Revision {task.revision_number} · added by {task.added_by}
                        </button>
                        <p className="mt-1 text-xs text-slate-500" aria-live="polite">{saving[task.id]}</p>
                      </td>
                      <td className="p-2">
                        <select
                          aria-label={`Task ${task.id} completion day`}
                          className="field-input min-w-32"
                          disabled={task.is_locked}
                          value={task.completion_day}
                          onChange={(event) => updateTaskLocal(task.id, "completion_day", Number(event.target.value))}
                          onBlur={() => flushTaskSave(task.id)}
                        >
                          {weekdays.map((day, index) => <option key={day} value={index}>{day}</option>)}
                        </select>
                      </td>
                      <td className="p-2">
                        {task.submission_status === "yes" ? (
                          <StatusBadge status={task.approved_at ? "approved" : "submitted"}>
                            {task.approved_at ? "Approved" : "Submitted (Yes)"}
                          </StatusBadge>
                        ) : (
                          <select
                            aria-label={`Task ${task.id} status`}
                            className="field-input min-w-40"
                            disabled={task.is_locked}
                            value={task.submission_status}
                            onChange={(event) => updateTaskLocal(task.id, "submission_status", event.target.value)}
                            onBlur={() => flushTaskSave(task.id)}
                          >
                            {statuses.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                          </select>
                        )}
                      </td>
                      <td className="p-2">
                        <input
                          aria-label={`Task ${task.id} considerations`}
                          className="field-input min-w-40"
                          disabled={task.is_locked}
                          value={task.considerations}
                          onChange={(event) => updateTaskLocal(task.id, "considerations", event.target.value)}
                          onBlur={() => flushTaskSave(task.id)}
                        />
                      </td>
                      <td className="p-2">
                        <input
                          aria-label={`Task ${task.id} link`}
                          className="field-input min-w-40"
                          disabled={task.is_locked}
                          value={task.link}
                          onChange={(event) => updateTaskLocal(task.id, "link", event.target.value)}
                          onBlur={() => flushTaskSave(task.id)}
                        />
                      </td>
                      <td className="p-2">
                        <input
                          aria-label={`Task ${task.id} comments`}
                          className="field-input min-w-40"
                          disabled={task.is_locked}
                          value={task.additional_comments}
                          onChange={(event) => updateTaskLocal(task.id, "additional_comments", event.target.value)}
                          onBlur={() => flushTaskSave(task.id)}
                        />
                      </td>
                      <td className="p-2">
                        <div className="flex flex-col gap-2">
                          <button
                            className="button-small"
                            type="button"
                            disabled={task.is_locked || !task.description.trim()}
                            onClick={() => submitTask(task)}
                          >
                            Submit for review
                          </button>
                          <button className="button-small" type="button" onClick={() => setSelectedTaskId(task.id)}>History</button>
                          {!task.approved_at && (
                            <button className="min-h-10 rounded-lg px-3 text-sm font-semibold text-danger hover:bg-danger-soft" type="button" disabled={task.is_locked} onClick={() => archiveTask(task)}>
                              Archive
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {tasks.length === 0 && <tr><td className="p-5 text-slate-500" colSpan="7">No tasks in this week yet.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <TaskDetailPanel
            taskId={selectedTaskId}
            weeklyPlans={carryForwardWeeks}
            onClose={() => setSelectedTaskId(null)}
            onChanged={refreshTasks}
          />
        </>
      )}
    </div>
  );
}

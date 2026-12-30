import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import TaskDetailPanel from "./TaskDetailPanel.jsx";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

const decisions = [
  ["approved", "Approve"],
  ["isnt_satisfactory", "Isn't satisfactory"],
  ["redo", "Request re-do"],
];

export default function SupervisorWorkPage({ canReview }) {
  const [plans, setPlans] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [queue, setQueue] = useState([]);
  const [comments, setComments] = useState({});
  const [monthlyComments, setMonthlyComments] = useState({});
  const [reviewDate, setReviewDate] = useState(new Date().toISOString().slice(0, 10));
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [error, setError] = useState("");
  const [busyTaskId, setBusyTaskId] = useState(null);

  const loadTeam = useCallback(async () => {
    setError("");
    try {
      const [monthPlans, teamTasks] = await Promise.all([
        api("/api/planning/monthly-plans/"),
        api("/api/planning/tasks/"),
      ]);
      setPlans(monthPlans);
      setTasks(teamTasks);
      if (canReview) setQueue(await api("/api/review/queue/"));
    } catch (requestError) {
      setError(requestError.message);
    }
  }, [canReview]);

  useEffect(() => {
    loadTeam();
  }, [loadTeam]);

  async function submitReview(task, decision) {
    setBusyTaskId(task.id);
    setError("");
    try {
      await api(`/api/review/tasks/${task.id}/`, {
        method: "POST",
        successToast: decision === "approved"
          ? "Task approved."
          : decision === "redo"
            ? "Task returned for rework."
            : "Task review completed.",
        body: JSON.stringify({
          decision,
          comment: comments[task.id] || "",
        }),
      });
      setComments((current) => ({ ...current, [task.id]: "" }));
      await loadTeam();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyTaskId(null);
    }
  }

  async function addMonthlyComment(plan) {
    const comment = monthlyComments[plan.id]?.trim();
    if (!comment) return;
    setBusyTaskId(`plan-${plan.id}`);
    setError("");
    try {
      await api(`/api/planning/monthly-plans/${plan.id}/comments/`, {
        method: "POST",
        successToast: "Review comment saved.",
        body: JSON.stringify({ comment, review_date: reviewDate }),
      });
      setMonthlyComments((current) => ({ ...current, [plan.id]: "" }));
      await loadTeam();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyTaskId(null);
    }
  }

  const countForPlan = (plan) => tasks.filter((task) => task.monthly_plan_id === plan.id);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="users"
        eyebrow="Team work management"
        title="Supervisor team overview"
        description="View plans and review submitted work for currently assigned employees."
      />

      {error && <p className="error-message" role="alert">{error}</p>}

      <section className="panel">
        <h3 className="text-lg font-semibold">Team monthly plans</h3>
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {plans.map((plan) => {
            const employeeTasks = countForPlan(plan);
            const waiting = employeeTasks.filter((task) => task.submitted_at && !task.reviewed_at && !task.approved_at).length;
            const approved = employeeTasks.filter((task) => task.approved_at).length;
            return (
              <article className="list-card" key={plan.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h4 className="font-semibold">{plan.employee_name}</h4>
                    <p className="text-sm text-slate-500">{plan.calendar_month.name} {plan.calendar_month.bs_year}</p>
                  </div>
                  <div className="flex gap-2 text-sm">
                    <StatusBadge tone="info">{employeeTasks.length} tasks</StatusBadge>
                    <StatusBadge tone="success">{approved} approved</StatusBadge>
                  </div>
                </div>
                {plan.goal && <p className="mt-3 text-sm text-slate-700">{plan.goal}</p>}
                {waiting > 0 && <p className="mt-2 text-sm font-medium text-warning">{waiting} waiting for review</p>}
                {plan.weekly_plans.length > 0 && (
                  <ul className="mt-3 flex flex-wrap gap-2">
                    {plan.weekly_plans.map((week) => (
                      <li className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700" key={week.id}>
                        Week {week.calendar_week.week_number}
                      </li>
                    ))}
                  </ul>
                )}
                {plan.comments.length > 0 && (
                  <ul className="mt-3 space-y-2 border-t border-slate-100 pt-3">
                    {plan.comments.map((item) => (
                      <li className="text-sm" key={item.id}>
                        <p>{item.comment}</p>
                        <p className="text-xs text-slate-500">{item.author_name} · {item.review_date}</p>
                      </li>
                    ))}
                  </ul>
                )}
                {canReview && (
                  <div className="mt-4 space-y-3 border-t border-slate-100 pt-3">
                    <label className="field-label">
                      Monthly review comment
                      <textarea
                        className="field-input min-h-20"
                        value={monthlyComments[plan.id] || ""}
                        onChange={(event) => setMonthlyComments((current) => ({ ...current, [plan.id]: event.target.value }))}
                      />
                    </label>
                    <div className="flex flex-wrap items-end gap-3">
                      <label className="field-label">
                        Review date
                        <input className="field-input" type="date" value={reviewDate} onChange={(event) => setReviewDate(event.target.value)} />
                      </label>
                      <button
                        className="button-secondary"
                        type="button"
                        disabled={busyTaskId === `plan-${plan.id}` || !(monthlyComments[plan.id] || "").trim()}
                        onClick={() => addMonthlyComment(plan)}
                      >
                        Save monthly comment
                      </button>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
          {plans.length === 0 && <p className="text-slate-500">No monthly plans are available in your authorized scope.</p>}
        </div>
      </section>

      {canReview && (
        <section className="panel">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="eyebrow">Supervisor review</p>
              <h3 className="mt-1 text-xl font-semibold">Review queue</h3>
            </div>
            <StatusBadge tone={queue.length ? "warning" : "neutral"}>{queue.length} awaiting review</StatusBadge>
          </div>
          <div className="mt-4 space-y-4">
            {queue.map((task) => (
              <article className="list-card" key={task.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-semibold">{task.employee_name}</p>
                    <p className="mt-1">{task.description}</p>
                    <p className="mt-1 text-sm text-slate-500">
                      Week {task.week_number} · Revision {task.submitted_revision} · Added by {task.added_by}
                    </p>
                  </div>
                  <button className="button-small" type="button" onClick={() => setSelectedTaskId(task.id)}>View details</button>
                </div>
                {task.considerations && <p className="mt-3 text-sm"><span className="font-semibold">Considerations:</span> {task.considerations}</p>}
                {task.link && <p className="mt-2"><a className="text-brand underline" href={task.link} target="_blank" rel="noreferrer">Open task link</a></p>}
                {task.progress_entries.length > 0 && (
                  <p className="mt-2 text-sm text-slate-600">Latest progress: {task.progress_entries[task.progress_entries.length - 1].message}</p>
                )}
                <label className="field-label mt-4">
                  Review comment
                  <textarea
                    className="field-input min-h-20"
                    value={comments[task.id] || ""}
                    onChange={(event) => setComments((current) => ({ ...current, [task.id]: event.target.value }))}
                  />
                </label>
                <div className="mt-3 flex flex-wrap gap-2">
                  {decisions.map(([decision, label]) => (
                    <button
                      className={decision === "approved" ? "button-primary" : "button-secondary"}
                      type="button"
                      key={decision}
                      disabled={busyTaskId === task.id || (decision === "redo" && !(comments[task.id] || "").trim())}
                      onClick={() => submitReview(task, decision)}
                    >
                      {busyTaskId === task.id ? "Saving…" : label}
                    </button>
                  ))}
                </div>
              </article>
            ))}
            {queue.length === 0 && <p className="py-3 text-slate-500">No tasks are waiting for your review.</p>}
          </div>
        </section>
      )}

      <TaskDetailPanel
        taskId={selectedTaskId}
        canAddProgress={false}
        onClose={() => setSelectedTaskId(null)}
        onChanged={loadTeam}
      />
    </div>
  );
}

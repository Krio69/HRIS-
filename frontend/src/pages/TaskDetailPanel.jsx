import { useEffect, useState } from "react";
import { api } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";
import Skeleton from "../components/Skeleton.jsx";

const days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];

export default function TaskDetailPanel({
  taskId,
  onClose,
  onChanged,
  weeklyPlans = [],
  canAddProgress = true,
}) {
  const [task, setTask] = useState(null);
  const [message, setMessage] = useState("");
  const [targetWeeklyPlan, setTargetWeeklyPlan] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!taskId) return;
    setError("");
    api(`/api/planning/tasks/${taskId}/`)
      .then(setTask)
      .catch((requestError) => setError(requestError.message));
  }, [taskId]);

  async function addProgress(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/api/planning/tasks/${taskId}/progress/`, {
        method: "POST",
        body: JSON.stringify({ message }),
        successToast: "Progress update added.",
      });
      setMessage("");
      const updated = await api(`/api/planning/tasks/${taskId}/`);
      setTask(updated);
      onChanged?.();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function carryForward() {
    if (!targetWeeklyPlan) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/planning/tasks/${taskId}/carry-forward/`, {
        method: "POST",
        body: JSON.stringify({ target_weekly_plan: Number(targetWeeklyPlan) }),
        successToast: "Linked task created in the selected week.",
      });
      onChanged?.();
      onClose?.();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  if (!taskId) return null;

  return (
    <section className="panel" aria-labelledby="task-detail-title">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="eyebrow">Task history</p>
          <h3 id="task-detail-title" className="mt-1 text-xl font-semibold">
            {task?.description || "Task details"}
          </h3>
        </div>
        <button className="button-small" type="button" onClick={onClose}>Close</button>
      </div>
      {error && <p className="error-message mt-4" role="alert">{error}</p>}
      {!task && !error && <Skeleton className="mt-4" label="Loading task details…" />}
      {task && (
        <div className="mt-4 grid gap-6 lg:grid-cols-2">
          <div className="space-y-4">
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <dt className="text-slate-500">Completion day</dt><dd>{days[task.completion_day]}</dd>
              <dt className="text-slate-500">Status</dt><dd><StatusBadge status={task.submission_status} /></dd>
              <dt className="text-slate-500">Added by</dt><dd>{task.added_by}</dd>
              <dt className="text-slate-500">Revision</dt><dd>{task.revision_number}</dd>
              {task.carry_forward_from_id && <><dt className="text-slate-500">Carried from</dt><dd>Task #{task.carry_forward_from_id}</dd></>}
            </dl>
            {task.considerations && <p><span className="font-semibold">Considerations:</span> {task.considerations}</p>}
            {task.link && <p><a className="text-brand underline" href={task.link} target="_blank" rel="noreferrer">Open task link</a></p>}
            {task.additional_comments && <p><span className="font-semibold">Additional comments:</span> {task.additional_comments}</p>}

            {task.submission_status === "postponed" && !task.is_locked && weeklyPlans.length > 0 && (
              <div className="rounded-lg border border-warning/30 bg-warning-soft p-4">
                <label className="field-label">
                  Carry this task into a later week
                  <select
                    className="field-input"
                    value={targetWeeklyPlan}
                    onChange={(event) => setTargetWeeklyPlan(event.target.value)}
                  >
                    <option value="">Choose a later week</option>
                    {weeklyPlans.map((plan) => (
                      <option key={plan.id} value={plan.id}>Week {plan.calendar_week.week_number}</option>
                    ))}
                  </select>
                </label>
                <button className="button-secondary mt-3" type="button" disabled={busy || !targetWeeklyPlan} onClick={carryForward}>
                  Create linked task
                </button>
              </div>
            )}

            {canAddProgress && (
              <form className="space-y-3 border-t border-slate-200 pt-4" onSubmit={addProgress}>
                <label className="field-label">
                  Add a progress update
                  <textarea className="field-input min-h-20" required value={message} onChange={(event) => setMessage(event.target.value)} />
                </label>
                <button className="button-secondary" type="submit" disabled={busy}>Add update</button>
              </form>
            )}
            <div>
              <h4 className="font-semibold">Progress</h4>
              <ul className="mt-2 space-y-3">
                {task.progress_entries.map((entry) => (
                  <li className="border-l-4 border-slate-200 pl-3" key={entry.id}>
                    <p>{entry.message}</p>
                    <p className="mt-1 text-xs text-slate-500">{entry.author_name} · {new Date(entry.created_at).toLocaleString()}</p>
                  </li>
                ))}
                {task.progress_entries.length === 0 && <li className="text-sm text-slate-500">No progress updates yet.</li>}
              </ul>
            </div>
          </div>

          <div className="space-y-5">
            <div>
              <h4 className="font-semibold">Review history</h4>
              <ol className="mt-2 space-y-3">
                {task.review_records.map((record) => (
                  <li className="rounded-lg border border-slate-200 p-3" key={record.id}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <StatusBadge status={record.decision}>
                        {record.decision_label}
                      </StatusBadge>
                      <span className="text-xs text-slate-500">Revision {record.revision_number} · {record.reviewer_name}</span>
                    </div>
                    {record.comment && <p className="mt-2 text-sm">{record.comment}</p>}
                    <p className="mt-1 text-xs text-slate-500">{new Date(record.created_at).toLocaleString()}</p>
                  </li>
                ))}
                {task.review_records.length === 0 && <li className="text-sm text-slate-500">No review decisions yet.</li>}
              </ol>
            </div>
            <div>
              <h4 className="font-semibold">Previous revisions</h4>
              <ol className="mt-2 space-y-3">
                {task.revisions.map((revision) => (
                  <li className="info-tile" key={revision.revision_number}>
                    <p className="font-medium">Revision {revision.revision_number}: {revision.description}</p>
                    {revision.reason && <p className="mt-1 text-sm text-slate-600">Supervisor feedback: {revision.reason}</p>}
                    <p className="mt-1 text-xs text-slate-500">{revision.author_name} · {new Date(revision.created_at).toLocaleString()}</p>
                  </li>
                ))}
                {task.revisions.length === 0 && <li className="text-sm text-slate-500">No previous revisions.</li>}
              </ol>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

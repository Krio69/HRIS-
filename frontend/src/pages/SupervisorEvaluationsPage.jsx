import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

const readinessItems = [
  ["attendance_entered", "Attendance has been entered"],
  ["all_reviewable_tasks_reviewed", "All submitted tasks have been reviewed"],
  ["review_date_set", "Review date has been set"],
  ["innovation_entered", "Innovation score has been entered"],
  ["teamwork_entered", "Teamwork score has been entered"],
  ["has_planned_tasks", "The month has planned tasks"],
];

export default function SupervisorEvaluationsPage({ canManage, canUnlock }) {
  const [options, setOptions] = useState({ employees: [], months: [] });
  const [employeeId, setEmployeeId] = useState("");
  const [monthId, setMonthId] = useState("");
  const [workbench, setWorkbench] = useState(null);
  const [innovation, setInnovation] = useState(null);
  const [teamwork, setTeamwork] = useState(null);
  const [comment, setComment] = useState("");
  const [reviewDate, setReviewDate] = useState("");
  const [unlockReason, setUnlockReason] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api("/api/evaluations/options/")
      .then((result) => {
        setOptions(result);
        if (result.employees.length) setEmployeeId(String(result.employees[0].id));
        if (result.months.length) setMonthId(String(result.months[0].id));
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  useEffect(() => {
    if (!employeeId || !monthId) {
      setWorkbench(null);
      return;
    }
    setError("");
    api(`/api/evaluations/monthly/workbench/?employee_id=${employeeId}&calendar_month_id=${monthId}`)
      .then(setWorkbench)
      .catch((requestError) => {
        setWorkbench(null);
        setError(requestError.message);
      });
  }, [employeeId, monthId, refresh]);

  useEffect(() => {
    if (!workbench) return;
    setInnovation(workbench.innovation_score);
    setTeamwork(workbench.teamwork_score);
    setComment(workbench.supervisor_comment || "");
    setReviewDate(workbench.review_date || "");
  }, [workbench]);

  async function createDraft() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api("/api/evaluations/monthly/", {
        method: "POST",
        body: JSON.stringify({
          employee_id: Number(employeeId),
          calendar_month_id: Number(monthId),
        }),
      });
      setNotice("Evaluation draft is ready.");
      setRefresh((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveDraft({ reload = true } = {}) {
    if (!workbench) return null;
    let evaluationId = workbench.id;
    if (!evaluationId) {
      const created = await api("/api/evaluations/monthly/", {
        method: "POST",
        body: JSON.stringify({
          employee_id: Number(employeeId),
          calendar_month_id: Number(monthId),
        }),
      });
      evaluationId = created.id;
    }
    const updated = await api(`/api/evaluations/monthly/${evaluationId}/`, {
      method: "PATCH",
      body: JSON.stringify({
        innovation_score: innovation === "" ? null : innovation,
        teamwork_score: teamwork === "" ? null : teamwork,
        supervisor_comment: comment,
        review_date: reviewDate || null,
      }),
    });
    if (reload) setWorkbench(updated);
    return evaluationId;
  }

  async function saveAndRefresh(action) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice("Evaluation saved.");
      setRefresh((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function finalise() {
    const evaluationId = await saveDraft({ reload: false });
    if (!evaluationId) return;
    await api(`/api/evaluations/monthly/${evaluationId}/finalise/`, { method: "POST", body: "{}" });
    setNotice("Monthly score finalised and locked.");
    setRefresh((current) => current + 1);
  }

  async function unlock() {
    if (!workbench?.id || !unlockReason.trim()) return;
    const created = await api(`/api/evaluations/monthly/${workbench.id}/unlock/`, {
      method: "POST",
      body: JSON.stringify({ reason: unlockReason }),
    });
    setUnlockReason("");
    setNotice(`Evaluation unlocked as revision ${created.revision}.`);
    setRefresh((current) => current + 1);
  }

  const canEdit = canManage && workbench?.id && !workbench.is_locked;
  const taskCount = workbench?.calculation?.planned_tasks || 0;
  const calculated = workbench?.calculation;

  return (
    <div className="space-y-6">
      <PageHeader
        icon="award"
        eyebrow="Supervisor workspace"
        title="Monthly evaluation"
        description="Check readiness, enter the required supervisor scores, and review the calculation before finalising."
      />

      {error && <p className="error-message" role="alert">{error}</p>}
      {notice && <p className="success-message" role="status">{notice}</p>}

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
        <p className="panel text-slate-600">No employees are available in your authorized evaluation scope.</p>
      )}

      {workbench && (
        <>
          <section className="panel">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-lg font-semibold">{workbench.employee_name} · {workbench.calendar_month.name} {workbench.calendar_month.bs_year}</h3>
                <p className="mt-1 text-sm text-slate-600">
                  Status: <StatusBadge status={workbench.status} />
                  {workbench.revision && ` · Revision ${workbench.revision}`}
                </p>
              </div>
              {workbench.is_locked && <StatusBadge tone="success">Final · locked</StatusBadge>}
              {!workbench.id && taskCount > 0 && canManage && (
                <button className="button-primary" type="button" disabled={busy} onClick={createDraft}>
                  Create evaluation draft
                </button>
              )}
            </div>

            {taskCount === 0 && (
              <p className="mt-4 info-tile text-sm text-slate-700">
                No tasks were planned for this month. It is not evaluated and cannot be finalised.
              </p>
            )}

            <div className="mt-5 grid gap-6 lg:grid-cols-[1fr_1.2fr]">
              <div>
                <h4 className="font-semibold">Readiness checklist</h4>
                <ul className="mt-3 space-y-2">
                  {readinessItems.map(([key, label]) => (
                    <li className="flex items-start gap-2 text-sm" key={key}>
                      <StatusBadge status={workbench.checklist[key] ? "ready" : "waiting"}>
                        {workbench.checklist[key] ? "Ready" : "Waiting"}
                      </StatusBadge>
                      <span>{label}</span>
                    </li>
                  ))}
                </ul>
                {workbench.checklist.pending_review_count > 0 && (
                  <p className="mt-3 text-sm text-warning">
                    {workbench.checklist.pending_review_count} submitted task(s) are still awaiting review.
                  </p>
                )}
              </div>

              {canEdit && (
                <div className="space-y-4">
                  <h4 className="font-semibold">Supervisor scores and review</h4>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <label className="field-label">
                      Innovative contributions (maximum {workbench.config.innovation_weight})
                      <input className="field-input" type="number" min="0" max={workbench.config.innovation_weight} step="0.01" value={innovation ?? ""} onChange={(event) => setInnovation(event.target.value)} />
                    </label>
                    <label className="field-label">
                      Teamwork and initiative (maximum {workbench.config.teamwork_weight})
                      <input className="field-input" type="number" min="0" max={workbench.config.teamwork_weight} step="0.01" value={teamwork ?? ""} onChange={(event) => setTeamwork(event.target.value)} />
                    </label>
                    <label className="field-label sm:col-span-2">
                      Review date
                      <input className="field-input" type="date" value={reviewDate} onChange={(event) => setReviewDate(event.target.value)} />
                    </label>
                    <label className="field-label sm:col-span-2">
                      Supervisor comment
                      <textarea className="field-input min-h-24" value={comment} onChange={(event) => setComment(event.target.value)} />
                    </label>
                  </div>
                  <div className="flex flex-wrap gap-3">
                    <button className="button-secondary" type="button" disabled={busy} onClick={() => saveAndRefresh(saveDraft)}>
                      Save draft
                    </button>
                    <button className="button-primary" type="button" disabled={busy || !workbench.checklist.ready_to_finalise} onClick={() => saveAndRefresh(finalise)}>
                      Finalise monthly score
                    </button>
                  </div>
                  {!workbench.checklist.ready_to_finalise && (
                    <p className="text-sm text-slate-600">Complete every checklist item before finalising.</p>
                  )}
                </div>
              )}
            </div>
          </section>

          <section className="panel">
            <h3 className="text-lg font-semibold">How is this calculated?</h3>
            <p className="mt-1 text-sm text-slate-600">
              Values come from the effective settings dated {workbench.config.effective_from}. Working hours are recorded but are not scored.
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
              <div className="info-tile">
                <h4 className="font-semibold">Work Plan</h4>
                <p className="mt-2 text-sm">{calculated.work_plan.numerator} approved latest revisions ÷ {calculated.work_plan.denominator} planned tasks × {calculated.work_plan.weight}</p>
                <p className="mt-2 text-xl font-bold">{calculated.work_plan.score ?? "—"}</p>
              </div>
              <div className="info-tile">
                <h4 className="font-semibold">Time Commitment</h4>
                <p className="mt-2 text-sm">
                  {calculated.time_commitment.present_days ?? "—"} present days ÷ {calculated.time_commitment.working_days ?? "—"} working days × {calculated.time_commitment.weight}
                </p>
                <p className="mt-2 text-xs text-slate-600">
                  Leave days: full {calculated.time_commitment.full_day_leave}, half {calculated.time_commitment.half_day_leave} × {calculated.time_commitment.half_day_leave_factor}, sick {calculated.time_commitment.sick_leave}.
                </p>
                <p className="mt-2 text-xl font-bold">{calculated.time_commitment.score ?? "—"}</p>
              </div>
              <div className="info-tile">
                <h4 className="font-semibold">Innovation</h4>
                <p className="mt-2 text-sm">Supervisor entry, capped at {calculated.innovation.cap}</p>
                <p className="mt-2 text-xl font-bold">{calculated.innovation.score ?? "—"}</p>
              </div>
              <div className="info-tile">
                <h4 className="font-semibold">Teamwork and Initiative</h4>
                <p className="mt-2 text-sm">Supervisor entry, capped at {calculated.teamwork.cap}</p>
                <p className="mt-2 text-xl font-bold">{calculated.teamwork.score ?? "—"}</p>
              </div>
            </div>
            <div className="score-total">
              <p className="text-lg font-semibold">
                Total: {calculated.total.rounded_score ?? "Not calculated"}
                {calculated.grade && ` · Grade ${calculated.grade}`}
              </p>
              {calculated.missing_inputs.length > 0 && (
                <p className="mt-1 text-sm text-slate-600">Waiting for: {calculated.missing_inputs.join(", ").replaceAll("_", " ")}.</p>
              )}
              <p className="mt-1 text-xs text-slate-500">The final grade uses the total rounded to {workbench.config.rounding_precision} decimal place(s).</p>
            </div>
          </section>

          {workbench.task_revisions.length > 0 && (
            <section className="panel">
              <h3 className="text-lg font-semibold">Task revisions counted</h3>
              <ul className="mt-3 space-y-2">
                {workbench.task_revisions.map((task) => (
                  <li className="flex flex-wrap justify-between gap-2 rounded-lg border border-slate-200 p-3 text-sm" key={task.task_id}>
                    <span>Task {task.task_id} · Week {task.week_number} · Latest revision {task.revision_number}</span>
                    <span>{task.approved_for_score ? "Approved · earns credit" : `Not approved${task.latest_review_decision ? ` · ${task.latest_review_decision}` : ""}`}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {canUnlock && workbench.is_locked && (
            <section className="panel">
              <h3 className="text-lg font-semibold">Unlock a final score</h3>
              <p className="mt-1 text-sm text-slate-600">Unlocking keeps the final version and creates a new editable revision. A reason is recorded in the audit log.</p>
              <label className="field-label mt-3">
                Reason for unlocking
                <textarea className="field-input min-h-20" required value={unlockReason} onChange={(event) => setUnlockReason(event.target.value)} />
              </label>
              <button className="button-secondary mt-3" type="button" disabled={busy || !unlockReason.trim()} onClick={() => saveAndRefresh(unlock)}>
                Unlock evaluation
              </button>
            </section>
          )}
        </>
      )}
    </div>
  );
}

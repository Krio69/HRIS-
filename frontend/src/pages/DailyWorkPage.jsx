import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

export default function DailyWorkPage({ canCreateOwn = false, canReviewTeam = false, canReviewAll = false }) {
  const [entries, setEntries] = useState([]);
  const [queue, setQueue] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [form, setForm] = useState({ work_date: new Date().toISOString().slice(0, 10), task_id: "", summary: "", details: "" });
  const [reviewComments, setReviewComments] = useState({});
  const [error, setError] = useState("");
  const [busyAction, setBusyAction] = useState("");

  async function load() {
    setError("");
    try {
      const requests = [api("/api/planning/daily-work/entries/")];
      if (canReviewTeam || canReviewAll) requests.push(api("/api/planning/daily-work/review-queue/"));
      const [dailyEntries, dailyQueue = []] = await Promise.all(requests);
      setEntries(dailyEntries);
      setQueue(dailyQueue);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    api("/api/planning/tasks/")
      .then(setTasks)
      .catch((requestError) => setError(requestError.message));
    load();
  }, []);

  async function saveEntry(event) {
    event.preventDefault();
    setError("");
    setBusyAction("save");
    try {
      await api("/api/planning/daily-work/entries/", {
        method: "POST",
        successToast: "Daily work draft saved.",
        body: JSON.stringify({
          work_date: form.work_date,
          task_id: form.task_id ? Number(form.task_id) : null,
          summary: form.summary,
          details: form.details,
        }),
      });
      setForm({ work_date: new Date().toISOString().slice(0, 10), task_id: "", summary: "", details: "" });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  async function submitEntry(entryId) {
    setError("");
    setBusyAction(`submit-${entryId}`);
    try {
      await api(`/api/planning/daily-work/entries/${entryId}/submit/`, {
        method: "POST",
        body: "{}",
        successToast: "Daily work submitted for review.",
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  async function reviewSubmission(submissionId, decision) {
    setError("");
    setBusyAction(`review-${submissionId}`);
    try {
      await api(`/api/planning/daily-work/submissions/${submissionId}/review/`, {
        method: "POST",
        successToast: decision === "approved" ? "Daily work approved." : "Daily work returned for changes.",
        body: JSON.stringify({ decision, comment: reviewComments[submissionId] || "" }),
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="briefcase"
        eyebrow="Employee daily reporting"
        title="Daily Work"
        description="Save drafts, link work to an existing task, and submit separate review history."
      />
      {error && <p className="error-message" role="alert">{error}</p>}

      {canCreateOwn && <form className="panel space-y-4" onSubmit={saveEntry}>
        <h3 className="text-lg font-semibold">New daily report</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="field-label">
            Work date
            <input className="field-input" type="date" required value={form.work_date} onChange={(event) => setForm({ ...form, work_date: event.target.value })} />
          </label>
          <label className="field-label">
            Linked weekly task (optional)
            <select className="field-input" value={form.task_id} onChange={(event) => setForm({ ...form, task_id: event.target.value })}>
              <option value="">No linked task</option>
              {tasks.map((task) => <option value={task.id} key={task.id}>{task.description}</option>)}
            </select>
          </label>
        </div>
        <label className="field-label">
          Summary
          <input className="field-input" required maxLength="250" value={form.summary} onChange={(event) => setForm({ ...form, summary: event.target.value })} />
        </label>
        <label className="field-label">
          Details
          <textarea className="field-input min-h-24" maxLength="4000" value={form.details} onChange={(event) => setForm({ ...form, details: event.target.value })} />
        </label>
        <button className="button-primary" type="submit" disabled={busyAction === "save"}>
          {busyAction === "save" ? "Saving…" : "Save draft"}
        </button>
      </form>}

      <section className="panel">
        <h3 className="text-lg font-semibold">My reports</h3>
        <div className="mt-4 space-y-3">
          {entries.map((entry) => (
            <article className="list-card" key={entry.id}>
              <div className="flex flex-wrap justify-between gap-2">
                <div>
                  <p className="font-semibold">{entry.work_date}</p>
                  <p className="mt-1">{entry.summary}</p>
                </div>
                <StatusBadge status={entry.status} />
              </div>
              {entry.details && <p className="mt-2 whitespace-pre-wrap text-sm text-slate-600">{entry.details}</p>}
              {entry.submission_history.map((submission) => (
                <div className="mt-3 border-t border-slate-100 pt-3 text-sm" key={submission.id}>
                  <p>Submission {submission.submission_number} · {submission.review_record ? submission.review_record.decision : "pending review"}</p>
                  {submission.review_record?.comment && <p className="mt-1 text-warning">Feedback: {submission.review_record.comment}</p>}
                </div>
              ))}
              {entry.status === "draft" || entry.status === "needs_changes" ? (
                <button
                  className="button-small mt-3"
                  type="button"
                  disabled={busyAction === `submit-${entry.id}`}
                  onClick={() => submitEntry(entry.id)}
                >
                  {busyAction === `submit-${entry.id}` ? "Submitting…" : "Submit for review"}
                </button>
              ) : null}
            </article>
          ))}
          {entries.length === 0 && <p className="text-sm text-slate-500">No daily reports yet.</p>}
        </div>
      </section>

      {(canReviewTeam || canReviewAll) && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Daily-work review queue</h3>
          <div className="mt-4 space-y-3">
            {queue.map((submission) => (
              <article className="list-card" key={submission.id}>
                <p className="font-semibold">{submission.employee_name} · {submission.work_date}</p>
                <p className="mt-1">{submission.summary}</p>
                {submission.details && <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{submission.details}</p>}
                <label className="field-label mt-3">
                  Review comment
                  <textarea className="field-input min-h-16" value={reviewComments[submission.id] || ""} onChange={(event) => setReviewComments((current) => ({ ...current, [submission.id]: event.target.value }))} />
                </label>
                <div className="mt-3 flex gap-2">
                  <button
                    className="button-primary"
                    type="button"
                    disabled={busyAction === `review-${submission.id}`}
                    onClick={() => reviewSubmission(submission.id, "approved")}
                  >
                    {busyAction === `review-${submission.id}` ? "Saving…" : "Approve"}
                  </button>
                  <button
                    className="button-secondary"
                    type="button"
                    disabled={busyAction === `review-${submission.id}`}
                    onClick={() => reviewSubmission(submission.id, "needs_changes")}
                  >
                    Request changes
                  </button>
                </div>
              </article>
            ))}
            {queue.length === 0 && <p className="text-sm text-slate-500">No daily reports await review.</p>}
          </div>
        </section>
      )}
    </div>
  );
}

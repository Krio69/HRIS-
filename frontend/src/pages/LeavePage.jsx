import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { confirmAction } from "../components/dialogs.js";

export default function LeavePage({ canApply = false, canReviewTeam = false, canReviewAll = false }) {
  const [types, setTypes] = useState([]);
  const [requests, setRequests] = useState([]);
  const [form, setForm] = useState({ leave_type_id: "", start_date: "", end_date: "", reason: "" });
  const [decisionReasons, setDecisionReasons] = useState({});
  const [error, setError] = useState("");
  const [busyAction, setBusyAction] = useState("");

  async function loadRequests() {
    try {
      setRequests(await api("/api/leave/requests/"));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    api("/api/leave/types/").then(setTypes).catch((requestError) => setError(requestError.message));
    loadRequests();
  }, []);

  async function submitRequest(event) {
    event.preventDefault();
    setError("");
    setBusyAction("submit");
    try {
      await api("/api/leave/requests/", {
        method: "POST",
        body: JSON.stringify(form),
        successToast: "Leave request submitted.",
      });
      setForm({ leave_type_id: "", start_date: "", end_date: "", reason: "" });
      await loadRequests();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  async function cancelRequest(requestId, wasApproved) {
    const reason = wasApproved
      ? await confirmAction({
        title: "Cancel approved leave?",
        message: "Your attendance for these dates will be restored.",
        inputLabel: "Why are you cancelling this approved leave?",
        confirmLabel: "Cancel leave",
        danger: true,
      })
      : "";
    if (wasApproved && reason === null) return;
    setError("");
    setBusyAction(`cancel-${requestId}`);
    try {
      await api(`/api/leave/requests/${requestId}/cancel/`, {
        method: "POST",
        body: JSON.stringify({ reason: reason || "" }),
        successToast: "Leave request cancelled.",
      });
      await loadRequests();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  async function decide(requestId, decision) {
    setError("");
    if (decision === "rejected" && !decisionReasons[requestId]?.trim()) {
      setError("Enter a reason before rejecting this request.");
      return;
    }
    setBusyAction(`decision-${requestId}`);
    try {
      await api(`/api/leave/requests/${requestId}/decision/`, {
        method: "POST",
        successToast: decision === "approved" ? "Leave request approved." : "Leave request rejected.",
        body: JSON.stringify({ decision, reason: decisionReasons[requestId] || "" }),
      });
      await loadRequests();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="sun"
        eyebrow="Employee and supervisor workspace"
        title="Leave"
        description="Submit leave requests and review decisions for your authorized scope."
      />
      {error && <p className="error-message" role="alert">{error}</p>}

      {canApply && <form className="panel space-y-4" onSubmit={submitRequest}>
        <h3 className="text-lg font-semibold">Request leave</h3>
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="field-label">
            Leave type
            <select className="field-input" required value={form.leave_type_id} onChange={(event) => setForm({ ...form, leave_type_id: event.target.value })}>
              <option value="">Choose a type</option>
              {types.map((type) => <option value={type.id} key={type.id}>{type.name}</option>)}
            </select>
          </label>
          <label className="field-label">
            Start date
            <input className="field-input" type="date" required value={form.start_date} onChange={(event) => setForm({ ...form, start_date: event.target.value })} />
          </label>
          <label className="field-label">
            End date
            <input className="field-input" type="date" required min={form.start_date} value={form.end_date} onChange={(event) => setForm({ ...form, end_date: event.target.value })} />
          </label>
        </div>
        <label className="field-label">
          Reason
          <textarea className="field-input min-h-24" required maxLength="2000" value={form.reason} onChange={(event) => setForm({ ...form, reason: event.target.value })} />
        </label>
        <button className="button-primary" type="submit" disabled={busyAction === "submit"}>
          {busyAction === "submit" ? "Submitting…" : "Submit leave request"}
        </button>
      </form>}

      <section className="panel">
        <h3 className="text-lg font-semibold">Leave requests</h3>
        <div className="mt-4 space-y-3">
          {requests.map((item) => (
            <article className="list-card" key={item.id}>
              <div className="flex flex-wrap justify-between gap-3">
                <div>
                  <p className="font-semibold">{item.leave_type_name} · {item.employee_name}</p>
                  <p className="mt-1 text-sm text-slate-600">{item.start_date} to {item.end_date}</p>
                </div>
                <StatusBadge status={item.status} />
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm">{item.reason}</p>
              {item.decision_reason && (
                <p className="mt-3 rounded-lg bg-warning-soft p-3 text-sm text-warning">
                  <span className="font-semibold">Decision reason:</span> {item.decision_reason}
                </p>
              )}
              {item.status === "pending" && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {(canReviewTeam || canReviewAll) ? (
                    <>
                      <label className="field-label min-w-[240px] flex-1">
                        Decision reason (required for rejection)
                        <textarea className="field-input min-h-16" value={decisionReasons[item.id] || ""} onChange={(event) => setDecisionReasons((current) => ({ ...current, [item.id]: event.target.value }))} />
                      </label>
                      <button
                        className="button-primary self-end"
                        type="button"
                        disabled={busyAction === `decision-${item.id}`}
                        onClick={() => decide(item.id, "approved")}
                      >
                        {busyAction === `decision-${item.id}` ? "Saving…" : "Approve"}
                      </button>
                      <button
                        className="button-danger self-end"
                        type="button"
                        disabled={busyAction === `decision-${item.id}`}
                        onClick={() => decide(item.id, "rejected")}
                      >
                        Reject
                      </button>
                    </>
                  ) : (
                    <button
                      className="button-secondary"
                      type="button"
                      disabled={busyAction === `cancel-${item.id}`}
                      onClick={() => cancelRequest(item.id)}
                    >
                      Cancel request
                    </button>
                  )}
                  {canApply && item.status === "approved" && (
                    <button
                      className="button-secondary mt-3"
                      type="button"
                      disabled={busyAction === `cancel-${item.id}`}
                      onClick={() => cancelRequest(item.id, true)}
                    >
                      {busyAction === `cancel-${item.id}` ? "Cancelling…" : "Cancel approved leave"}
                    </button>
                  )}
                </div>
              )}
            </article>
          ))}
          {requests.length === 0 && <p className="text-sm text-slate-500">No leave requests are visible.</p>}
        </div>
      </section>
    </div>
  );
}

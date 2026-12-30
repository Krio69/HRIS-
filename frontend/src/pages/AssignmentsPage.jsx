import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

export default function AssignmentsPage() {
  const [users, setUsers] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [form, setForm] = useState({ employee_id: "", supervisor_id: "", valid_from: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadPageData() {
    try {
      const [allUsers, allAssignments] = await Promise.all([
        api("/api/accounts/users/"),
        api("/api/organisation/supervisor-assignments/"),
      ]);
      setUsers(allUsers.filter((user) => user.is_active));
      setAssignments(allAssignments);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    loadPageData();
  }, []);

  const employees = users.filter((user) => user.employee_profile_id);
  const supervisors = users.filter((user) => user.permissions.includes("organisation.supervise"));

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/organisation/supervisor-assignments/", {
        method: "POST",
        body: JSON.stringify(form),
        successToast: "Supervisor assignment saved.",
      });
      setForm({ employee_id: "", supervisor_id: "", valid_from: "" });
      await loadPageData();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="link"
        eyebrow="Administration"
        title="Supervisor assignments"
        description="Assign an employee to a supervisor. A new assignment closes the current one."
      />

      <section className="panel">
        <h3 className="text-lg font-semibold">Add an assignment</h3>
        <form className="mt-4 grid gap-4 sm:grid-cols-3" onSubmit={submit}>
          <label className="field-label">
            Employee
            <select className="field-input" required value={form.employee_id} onChange={(event) => setForm({ ...form, employee_id: event.target.value })}>
              <option value="">Choose employee</option>
              {employees.map((employee) => <option key={employee.id} value={employee.employee_profile_id}>{employee.first_name} {employee.last_name} ({employee.username})</option>)}
            </select>
          </label>
          <label className="field-label">
            Supervisor
            <select className="field-input" required value={form.supervisor_id} onChange={(event) => setForm({ ...form, supervisor_id: event.target.value })}>
              <option value="">Choose supervisor</option>
              {supervisors.map((supervisor) => <option key={supervisor.id} value={supervisor.id}>{supervisor.first_name} {supervisor.last_name} ({supervisor.username})</option>)}
            </select>
          </label>
          <label className="field-label">Start date<input className="field-input" type="date" required value={form.valid_from} onChange={(event) => setForm({ ...form, valid_from: event.target.value })} /></label>
          {error && <p className="error-message sm:col-span-3" role="alert">{error}</p>}
          <div className="sm:col-span-3"><button className="button-primary" disabled={busy || employees.length === 0 || supervisors.length === 0} type="submit">{busy ? "Saving…" : "Save assignment"}</button></div>
        </form>
        {(employees.length === 0 || supervisors.length === 0) && (
          <p className="mt-3 text-sm text-slate-600">Create at least one active employee and one active supervisor account first.</p>
        )}
      </section>

      <section className="panel">
        <h3 className="text-lg font-semibold">Assignment history</h3>
        <div className="mt-4 overflow-x-auto">
          <table className="data-table w-full min-w-[620px] text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-500"><tr><th className="py-3 pr-4">Employee</th><th className="py-3 pr-4">Supervisor</th><th className="py-3 pr-4">Valid from</th><th className="py-3 pr-4">Valid to</th><th className="py-3">Status</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {assignments.map((assignment) => (
                <tr key={assignment.id}>
                  <td className="py-3 pr-4">{assignment.employee_name || assignment.employee_username}</td>
                  <td className="py-3 pr-4">{assignment.supervisor_name || assignment.supervisor_username}</td>
                  <td className="py-3 pr-4">{assignment.valid_from}</td>
                  <td className="py-3 pr-4">{assignment.valid_to || "—"}</td>
                  <td className="py-3"><StatusBadge tone={assignment.valid_to ? "neutral" : "success"}>{assignment.valid_to ? "Ended" : "Active"}</StatusBadge></td>
                </tr>
              ))}
              {assignments.length === 0 && <tr><td className="py-5 text-slate-500" colSpan="5">No assignments yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { confirmAction } from "../components/dialogs.js";
import { notifyToast } from "../components/toasts.js";

const employeeTypes = [
  ["intern", "Intern"],
  ["elucidator", "Elucidator"],
  ["employee", "Employee"],
];
const hrAssignableGroups = new Set(["Employee", "Supervisor", "Department Head"]);

function DirectoryField({ kind, label, options, value, onChange, onAdd }) {
  return (
    <div>
      <label className="field-label">
        {label}
        <select className="field-input" value={value} onChange={(event) => onChange(event.target.value)}>
          <option value="">Not assigned</option>
          {options.map((option) => <option key={option.id} value={option.id}>{option.name}</option>)}
        </select>
      </label>
      {options.length === 0 && <p className="mt-1 text-xs text-slate-500">No {kind}s have been added yet.</p>}
      {onAdd && (
        <button className="min-h-11 text-sm font-semibold text-brand hover:underline" type="button" onClick={() => onAdd(kind)}>
          + Add {kind}
        </button>
      )}
    </div>
  );
}

export default function UsersPage({ user: actor }) {
  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [directory, setDirectory] = useState({ departments: [], designations: [], supervisors: [] });
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    employee_type: "intern",
    department: "",
    designation: "",
    supervisor: "",
    can_manage_attendance: false,
    groups: [],
  });
  const [editingUserId, setEditingUserId] = useState(null);
  const [editingGroups, setEditingGroups] = useState([]);
  const [credential, setCredential] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const permissions = new Set(actor.permissions || []);
  const assignableRoles = roles.filter((role) => (
    actor.is_platform_superuser || hrAssignableGroups.has(role.name)
  ));

  async function loadUsers() {
    try {
      setUsers(await api("/api/accounts/users/"));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function loadRoles() {
    if (!permissions.has("roles.view")) return;
    try {
      const result = await api("/api/accounts/roles/");
      setRoles(result.roles);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function loadDirectory() {
    if (!permissions.has("users.create")) return;
    try {
      setDirectory(await api("/api/organisation/directory/"));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    loadUsers();
    loadRoles();
    loadDirectory();
  }, []);

  async function addDirectoryEntry(kind) {
    const name = await confirmAction({
      title: `Add a ${kind}`,
      message: "It will be available for every new account.",
      inputLabel: `New ${kind} name`,
      confirmLabel: `Add ${kind}`,
    });
    if (!name?.trim()) return;
    setError("");
    try {
      const entry = await api(`/api/organisation/${kind}s/`, {
        method: "POST",
        body: JSON.stringify({ name: name.trim() }),
        successToast: `"${name.trim()}" added.`,
      });
      await loadDirectory();
      setForm((current) => ({ ...current, [kind]: String(entry.id) }));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function createUser(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const created = await api("/api/accounts/users/", {
        method: "POST",
        successToast: "User account created.",
        body: JSON.stringify({
          ...form,
          department: form.department || null,
          designation: form.designation || null,
          supervisor: form.supervisor || null,
        }),
      });
      setCredential({
        username: created.username,
        password: created.one_time_password,
        heading: "One-time password",
        verificationSent: created.email_verification_sent,
      });
      setForm({
        full_name: "",
        email: "",
        employee_type: "intern",
        department: "",
        designation: "",
        supervisor: "",
        can_manage_attendance: false,
        groups: [],
      });
      await loadUsers();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function setActive(target, isActive) {
    setError("");
    try {
      await api(`/api/accounts/users/${target.id}/status/`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: isActive }),
        successToast: isActive ? "User account reactivated." : "User account deactivated.",
      });
      await loadUsers();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function deleteUser(target) {
    const name = `${target.first_name} ${target.last_name}`.trim() || target.username;
    const confirmed = await confirmAction({
      title: "Delete this account?",
      message: `${name} (${target.username}) will be removed from the user list and can no longer sign in. Any work, leave and attendance records are kept. This cannot be undone. To block access temporarily, use Deactivate.`,
      confirmLabel: "Delete account",
      danger: true,
    });
    if (!confirmed) return;
    setError("");
    try {
      await api(`/api/accounts/users/${target.id}/`, { method: "DELETE", successToast: "User account deleted." });
      if (editingUserId === target.id) setEditingUserId(null);
      await loadUsers();
    } catch (requestError) {
      setError(requestError.message);
      notifyToast(requestError.message, "error");
    }
  }

  function startEditingGroups(target) {
    const currentGroupIds = roles
      .filter((role) => target.groups.includes(role.name))
      .map((role) => role.id);
    setEditingUserId(target.id);
    setEditingGroups(currentGroupIds);
  }

  async function saveGroups(target) {
    setError("");
    setBusy(true);
    try {
      await api(`/api/accounts/users/${target.id}/groups/`, {
        method: "POST",
        body: JSON.stringify({ groups: editingGroups }),
        successToast: "User access groups updated.",
      });
      setEditingUserId(null);
      await loadUsers();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function resetPassword(target) {
    setError("");
    setCredential(null);
    try {
      const result = await api(`/api/accounts/users/${target.id}/reset-password/`, {
        method: "POST",
        successToast: "Temporary password created. View it in the secure account dialog.",
      });
      setCredential({ username: result.username, password: result.temporary_password, heading: "Temporary password" });
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function resendVerification(target) {
    setError("");
    try {
      await api(`/api/accounts/users/${target.id}/resend-verification/`, {
        method: "POST",
        successToast: "Verification email request completed.",
      });
      await loadUsers();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  function toggleGroup(groupId, selected) {
    setEditingGroups((current) => (
      selected ? [...new Set([...current, groupId])] : current.filter((id) => id !== groupId)
    ));
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="users"
        eyebrow="Administration"
        title="User accounts"
        description="Create accounts, assign access groups, and deactivate, reactivate or delete users."
      />

      {credential && (
        <section className="rounded-2xl border border-success/40 bg-success-soft p-5 shadow-card" aria-live="polite">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 className="font-semibold text-success">{credential.heading} — show this to the user now</h3>
              <p className="mt-2 text-sm text-success">This credential is shown only once. The user must change it at first sign-in.</p>
              <p className="mt-2 text-sm text-success">
                {credential.verificationSent
                  ? "An email verification link was sent to the organization email."
                  : "The verification email could not be delivered. Resend it after confirming the mail configuration."}
              </p>
              <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
                <div><dt className="font-semibold">Organization Email / Username</dt><dd className="font-mono">{credential.username}</dd></div>
                <div><dt className="font-semibold">Password</dt><dd className="font-mono">{credential.password}</dd></div>
              </dl>
            </div>
            <button className="button-secondary" type="button" onClick={() => setCredential(null)}>Dismiss</button>
          </div>
        </section>
      )}

      {permissions.has("users.create") && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Create a user</h3>
          <form className="mt-4 grid gap-4 sm:grid-cols-2" onSubmit={createUser}>
            <label className="field-label sm:col-span-2">Full Name *<input className="field-input" autoComplete="name" required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></label>
            <label className="field-label sm:col-span-2">
              Organization Email *
              <input className="field-input" autoComplete="email" required type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
              <span className="mt-1 block text-xs font-normal text-slate-500">This will also be the user's login username.</span>
            </label>
            <label className="field-label">
              Employee Type *
              <select className="field-input" value={form.employee_type} onChange={(event) => setForm({ ...form, employee_type: event.target.value })}>
                {employeeTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <DirectoryField
              kind="department"
              label="Department"
              options={directory.departments}
              value={form.department}
              onChange={(value) => setForm((current) => ({ ...current, department: value }))}
              onAdd={permissions.has("organisation.manage_departments") ? addDirectoryEntry : null}
            />
            <DirectoryField
              kind="designation"
              label="Designation"
              options={directory.designations}
              value={form.designation}
              onChange={(value) => setForm((current) => ({ ...current, designation: value }))}
              onAdd={permissions.has("organisation.manage_designations") ? addDirectoryEntry : null}
            />
            <label className="field-label">
              Supervisor
              <select className="field-input" value={form.supervisor} onChange={(event) => setForm({ ...form, supervisor: event.target.value })}>
                <option value="">Not assigned</option>
                {directory.supervisors.map((supervisor) => <option key={supervisor.id} value={supervisor.id}>{supervisor.name}</option>)}
              </select>
            </label>
            {permissions.has("roles.assign") && (
              <fieldset className="sm:col-span-2">
                <legend className="field-label">Access groups (assigned separately from employee type)</legend>
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  {assignableRoles.map((role) => (
                    <label key={role.id} className="flex min-h-11 items-center gap-3 text-sm">
                      <input
                        className="h-5 w-5 accent-brand"
                        type="checkbox"
                        checked={form.groups.includes(role.id)}
                        onChange={(event) => setForm({
                          ...form,
                          groups: event.target.checked
                            ? [...form.groups, role.id]
                            : form.groups.filter((id) => id !== role.id),
                        })}
                      />
                      {role.name}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {actor.is_platform_superuser && (
              <label className="flex min-h-11 items-center gap-3 text-sm font-medium sm:col-span-2">
                <input className="h-5 w-5 accent-brand" type="checkbox" checked={form.can_manage_attendance} onChange={(event) => setForm({ ...form, can_manage_attendance: event.target.checked })} />
                Grant individual attendance access
              </label>
            )}
            {error && <p className="error-message sm:col-span-2" role="alert">{error}</p>}
            <div className="sm:col-span-2">
              <button className="button-primary" disabled={busy} type="submit">{busy ? "Creating…" : "Create account"}</button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <h3 className="text-lg font-semibold">All accounts</h3>
        <div className="mt-4 overflow-x-auto">
          <table className="data-table w-full min-w-[850px] text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr><th className="py-3 pr-4">Name / organization email</th><th className="py-3 pr-4">Employee type</th><th className="py-3 pr-4">Email verification</th><th className="py-3 pr-4">Access groups</th><th className="py-3 pr-4">Attendance access</th><th className="py-3 pr-4">Status</th><th className="py-3">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((target) => (
                <tr key={target.id}>
                  <td className="py-3 pr-4"><span className="block font-medium">{target.first_name} {target.last_name}</span><span className="text-slate-500">{target.email || "No organization email"}</span><span className="block text-xs text-slate-500">Username: {target.username}</span>{target.is_superuser && <span className="ml-2 text-xs font-semibold text-warning">Platform superuser</span>}</td>
                  <td className="py-3 pr-4">{employeeTypes.find(([value]) => value === target.employee_type)?.[1] || "—"}</td>
                  <td className="py-3 pr-4"><StatusBadge status={target.email_verified ? "verified" : "not_verified"}>{target.email_verified ? "Verified" : "Not verified"}</StatusBadge></td>
                  <td className="py-3 pr-4">
                    {editingUserId === target.id ? (
                      <div className="space-y-2">
                        {assignableRoles.map((role) => (
                          <label key={role.id} className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              checked={editingGroups.includes(role.id)}
                              onChange={(event) => toggleGroup(role.id, event.target.checked)}
                            />
                            {role.name}
                          </label>
                        ))}
                        <div className="flex gap-2">
                          <button className="button-small" type="button" disabled={busy} onClick={() => saveGroups(target)}>Save groups</button>
                          <button className="button-small" type="button" onClick={() => setEditingUserId(null)}>Cancel</button>
                        </div>
                      </div>
                    ) : (
                      <span>{target.groups.join(", ") || "No groups"}</span>
                    )}
                  </td>
                  <td className="py-3 pr-4">{target.permissions.includes("attendance.manage") ? "Yes" : "No"}</td>
                  <td className="py-3 pr-4"><StatusBadge status={target.is_active ? "active" : "inactive"}>{target.is_active ? "Active" : "Inactive"}</StatusBadge></td>
                  <td className="py-3">
                    <div className="flex flex-wrap gap-2">
                      {permissions.has("roles.assign")
                        && editingUserId !== target.id
                        && (actor.is_platform_superuser || !target.is_superuser) && (
                        <button className="button-small" type="button" disabled={target.id === actor.id} onClick={() => startEditingGroups(target)}>Edit groups</button>
                      )}
                      {permissions.has("users.reset_password") && !target.is_superuser && (
                        <button className="button-small" type="button" onClick={() => resetPassword(target)}>Reset password</button>
                      )}
                      {permissions.has("users.update") && !target.email_verified && target.email && (
                        <button className="button-small" type="button" onClick={() => resendVerification(target)}>Resend verification email</button>
                      )}
                      {permissions.has("users.deactivate")
                        && (actor.is_platform_superuser || !target.is_superuser) && (
                        <button className={`button-small ${target.is_active ? "text-danger hover:bg-danger-soft" : ""}`} type="button" onClick={() => setActive(target, !target.is_active)}>
                          {target.is_active ? "Deactivate" : "Reactivate"}
                        </button>
                      )}
                      {permissions.has("users.deactivate")
                        && target.id !== actor.id
                        && (actor.is_platform_superuser || !target.is_superuser) && (
                        <button className="button-small text-danger hover:bg-danger-soft" type="button" onClick={() => deleteUser(target)}>Delete</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {users.length === 0 && <tr><td className="py-5 text-slate-500" colSpan="7">No users yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {error && <p className="error-message" role="alert">{error}</p>}
    </div>
  );
}

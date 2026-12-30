import { useEffect, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";

export default function RolesPage({ user }) {
  const [roles, setRoles] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [newName, setNewName] = useState("");
  const [roleName, setRoleName] = useState("");
  const [selectedPermissions, setSelectedPermissions] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const permissionSet = new Set(user.permissions || []);
  const selectedRole = roles.find((role) => String(role.id) === selectedId);

  async function loadRoles() {
    try {
      const result = await api("/api/accounts/roles/");
      setRoles(result.roles);
      setCatalog(result.permissions);
      if (!selectedId && result.roles.length) setSelectedId(String(result.roles[0].id));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    loadRoles();
  }, []);

  useEffect(() => {
    if (selectedRole) {
      setSelectedPermissions(selectedRole.permissions);
      setRoleName(selectedRole.name);
    }
  }, [selectedId, roles]);

  async function createRole(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/accounts/roles/", {
        method: "POST",
        body: JSON.stringify({ name: newName }),
        successToast: "Role created.",
      });
      setNewName("");
      await loadRoles();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function savePermissions(event) {
    event.preventDefault();
    if (!selectedRole) return;
    setError("");
    setBusy(true);
    try {
      await api(`/api/accounts/roles/${selectedRole.id}/permissions/`, {
        method: "PUT",
        body: JSON.stringify({ permissions: selectedPermissions }),
        successToast: "Role permissions updated.",
      });
      await loadRoles();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function renameSelectedRole(event) {
    event.preventDefault();
    if (!selectedRole) return;
    setError("");
    setBusy(true);
    try {
      await api(`/api/accounts/roles/${selectedRole.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ name: roleName }),
        successToast: "Role name updated.",
      });
      await loadRoles();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function togglePermission(code) {
    setSelectedPermissions((current) => (
      current.includes(code) ? current.filter((value) => value !== code) : [...current, code]
    ));
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon="shield"
        eyebrow="Access control"
        title="Roles and permissions"
        description="Roles are groups of permissions. A person may belong to more than one group."
      />

      {permissionSet.has("roles.create") && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Create a role</h3>
          <form className="mt-4 flex flex-wrap gap-3" onSubmit={createRole}>
            <label className="field-label min-w-64 flex-1">
              Role name
              <input className="field-input" required value={newName} onChange={(event) => setNewName(event.target.value)} />
            </label>
            <button className="button-primary self-end" disabled={busy} type="submit">{busy ? "Creating…" : "Create role"}</button>
          </form>
        </section>
      )}

      <section className="panel">
        <h3 className="text-lg font-semibold">Available roles</h3>
        <ul className="mt-4 divide-y divide-slate-100">
          {roles.map((role) => (
            <li key={role.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <button
                type="button"
                className="text-left font-medium text-brand"
                aria-pressed={selectedId === String(role.id)}
                onClick={() => setSelectedId(String(role.id))}
              >
                {role.name}
              </button>
              <span className="text-sm text-slate-600">{role.member_count} member(s), {role.permissions.length} permission(s)</span>
            </li>
          ))}
          {roles.length === 0 && <li className="py-4 text-slate-500">No roles have been configured.</li>}
        </ul>
      </section>

      {selectedRole && user.is_platform_superuser && permissionSet.has("roles.manage_permissions") && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Permissions for {selectedRole.name}</h3>
          <p className="mt-1 text-sm text-slate-600">Only platform superusers can save permission changes.</p>
          <form className="mt-4 space-y-4" onSubmit={savePermissions}>
            <div className="grid gap-3 sm:grid-cols-2">
              {catalog.map((permission) => (
                <label key={permission.code} className="flex min-h-11 items-center gap-3 text-sm">
                  <input
                    className="h-5 w-5 accent-brand"
                    type="checkbox"
                    checked={selectedPermissions.includes(permission.code)}
                    onChange={() => togglePermission(permission.code)}
                  />
                  <span><span className="font-medium">{permission.code}</span><span className="block text-slate-500">{permission.label}</span></span>
                </label>
              ))}
            </div>
            <button className="button-primary" disabled={busy} type="submit">{busy ? "Saving…" : "Save permissions"}</button>
          </form>
        </section>
      )}

      {selectedRole && permissionSet.has("roles.update") && !["Super User", "HR Administrator", "Supervisor", "Employee", "Department Head"].includes(selectedRole.name) && (
        <section className="panel">
          <h3 className="text-lg font-semibold">Rename role</h3>
          <form className="mt-4 flex flex-wrap gap-3" onSubmit={renameSelectedRole}>
            <label className="field-label min-w-64 flex-1">
              Role name
              <input className="field-input" required value={roleName} onChange={(event) => setRoleName(event.target.value)} />
            </label>
            <button className="button-primary self-end" disabled={busy} type="submit">{busy ? "Saving…" : "Save name"}</button>
          </form>
        </section>
      )}

      {error && <p className="error-message" role="alert">{error}</p>}
    </div>
  );
}

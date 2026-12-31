import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import PageHeader from "../components/PageHeader.jsx";
import { CompletionBar, EmployeeOverviewView, PersonalDetailsView } from "../components/ProfileSections.jsx";
import Skeleton from "../components/Skeleton.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { confirmAction } from "../components/dialogs.js";

const PROFILES_URL = "/api/accounts/profiles/";
const formatTime = (value) => new Date(value).toLocaleString();

function EmploymentForm({ profile, onSaved, onCancel }) {
  const { employment, employment_options: options } = profile;
  const [form, setForm] = useState({
    employee_id: employment.employee_id,
    department: employment.department?.id || "",
    designation: employment.designation?.id || "",
    started_on: employment.started_on,
    employee_type: employment.employee_type,
    employment_status: employment.employment_status,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const selects = [
    ["department", "Department", options.departments.map(({ id, name }) => [id, name])],
    ["designation", "Designation", options.designations.map(({ id, name }) => [id, name])],
    ["employee_type", "Employee type", options.employee_types],
    ["employment_status", "Employment status", options.employment_statuses],
  ];
  const change = (event) => setForm((current) => ({ ...current, [event.target.name]: event.target.value }));

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onSaved(await api(`${PROFILES_URL}${profile.id}/employment/`, {
        method: "PATCH",
        body: JSON.stringify({
          ...form,
          department: form.department || null,
          designation: form.designation || null,
          started_on: form.started_on || null,
          employee_type: form.employee_type || null,
        }),
        successToast: "Employment information updated.",
      }));
    } catch (requestError) {
      setError(requestError.message);
      setBusy(false);
    }
  }

  return (
    <form className="panel space-y-5" onSubmit={save}>
      <h3 className="section-title">Update employment information</h3>
      {error && <p className="error-message" role="alert">{error}</p>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <label className="field-label">Employee ID<input className="field-input" name="employee_id" maxLength="30" value={form.employee_id} onChange={change} /></label>
        <label className="field-label">Date of joining (AD)<input className="field-input" name="started_on" type="date" value={form.started_on} onChange={change} /></label>
        {selects.map(([name, label, choices]) => (
          <label className="field-label" key={name}>
            {label}
            <select className="field-input" name={name} value={form[name]} onChange={change}>
              <option value="">Not assigned</option>
              {choices.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
            </select>
          </label>
        ))}
      </div>
      <div className="flex flex-wrap gap-3">
        <button className="button-primary" type="submit" disabled={busy}>{busy ? "Saving…" : "Save employment information"}</button>
        <button className="button-secondary" type="button" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function ReviewPanel({ profile, onReviewed }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function review(decision) {
    setError("");
    if (decision === "request_changes" && !note.trim()) {
      setError("Describe the corrections the employee needs to make.");
      return;
    }
    if (decision === "approve" && !(await confirmAction({
      title: "Approve this profile?",
      message: `${profile.name} will be told that the profile is approved.`,
      confirmLabel: "Approve profile",
    }))) return;
    setBusy(true);
    try {
      onReviewed(await api(`${PROFILES_URL}${profile.id}/review/`, {
        method: "POST",
        body: JSON.stringify({ decision, note, submitted_at: profile.submitted_at }),
        successToast: decision === "approve" ? "Profile approved." : "Corrections requested.",
      }));
    } catch (requestError) {
      setError(requestError.message);
      setBusy(false);
    }
  }

  return (
    <section className="panel space-y-4">
      <h3 className="section-title">Review this submission</h3>
      <p className="text-sm text-slate-600">Submitted {formatTime(profile.submitted_at)}. Check both sections below first.</p>
      {profile.hr_note && <p className="info-tile whitespace-pre-line text-sm">Previous correction request: {profile.hr_note}</p>}
      {error && <p className="error-message" role="alert">{error}</p>}
      <label className="field-label">
        Message to the employee (required for corrections)
        <textarea className="field-input" rows="3" maxLength="1000" value={note} onChange={(event) => setNote(event.target.value)} />
      </label>
      <div className="flex flex-wrap gap-3">
        <button className="button-primary" type="button" disabled={busy} onClick={() => review("approve")}>Approve</button>
        <button className="button-secondary" type="button" disabled={busy} onClick={() => review("request_changes")}>Request Corrections</button>
      </div>
    </section>
  );
}

function History({ userId }) {
  const [events, setEvents] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api(`${PROFILES_URL}${userId}/history/`).then(setEvents).catch((requestError) => setError(requestError.message));
  }, [userId]);
  if (error) return <p className="error-message" role="alert">{error}</p>;
  if (!events) return <Skeleton className="panel" label="Loading change history…" />;
  return (
    <section className="panel space-y-3">
      <p className="text-sm text-slate-600">Shows which fields changed. Private values are never recorded here.</p>
      {events.length === 0 && <p className="text-slate-600">No changes yet.</p>}
      {events.map((event) => (
        <article className="list-card" key={event.id}>
          <div className="flex flex-wrap justify-between gap-2">
            <h4 className="font-semibold">{event.action}</h4>
            <time className="text-sm text-slate-500">{formatTime(event.created_at)}</time>
          </div>
          <p className="mt-1 text-sm text-slate-700">By {event.actor}</p>
          {event.changed_fields.length > 0 && <p className="mt-1 text-sm text-slate-500">{event.changed_fields.join(", ")}</p>}
        </article>
      ))}
    </section>
  );
}

function PhoneLink({ number }) {
  return <a className="font-semibold text-brand underline" href={`tel:${number.replace(/[^\d+]/g, "")}`}>{number}</a>;
}

/** The details needed first in an emergency, above the full profile. */
function EmergencyCard({ values }) {
  const phones = (...given) => {
    const numbers = given.filter(Boolean);
    if (numbers.length === 0) return "Not provided";
    return numbers.map((number, index) => <span className="mr-3 inline-block" key={index}><PhoneLink number={number} /></span>);
  };
  const contacts = values.emergency_contacts?.length ? values.emergency_contacts : [{}];
  const items = [
    ...contacts.map((contact, index) => [
      `Emergency contact ${index + 1}`,
      <>
        <span className="block">
          {[contact.name, contact.relation && `(${contact.relation})`].filter(Boolean).join(" ") || "Not provided"}
        </span>
        {contact.name && phones(contact.phone, contact.alternate_phone)}
        {contact.address && <span className="block font-normal">{contact.address}</span>}
      </>,
    ]),
    ["Employee's phone", phones(values.contact_number, values.official_mobile, values.personal_telephone)],
    ["Blood group", values.blood_group || "Not provided"],
  ];
  return (
    <section className="rounded-xl border-2 border-danger/50 bg-danger-soft p-5" aria-label="In an emergency">
      <h3 className="text-lg font-semibold text-danger">In an emergency</h3>
      <dl className="mt-3 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {items.map(([label, value]) => (
          <div className="min-w-0" key={label}>
            <dt className="text-sm text-slate-600">{label}</dt>
            <dd className="mt-1 break-words font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const tabs = [["personal", "Personal Details"], ["overview", "Employee Overview"], ["history", "Change history"]];

function ProfileDetail({ userId, permissions, onBack }) {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("personal");
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    api(`${PROFILES_URL}${userId}/`).then(setProfile).catch((requestError) => setError(requestError.message));
  }, [userId]);

  const back = <button className="button-small" type="button" onClick={onBack}>Back to all employees</button>;
  if (!profile) {
    return (
      <div className="space-y-5">
        {back}
        {error ? <p className="error-message" role="alert">{error}</p> : <Skeleton className="panel" label="Loading profile…" rows={5} />}
      </div>
    );
  }
  const mayAct = !profile.is_self || permissions.superuser;
  const canEdit = permissions.manageEmployment && mayAct && profile.employment.has_record;
  return (
    <div className="space-y-5">
      {back}
      <section className="panel grid items-center gap-5 md:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0">
          <h3 className="break-words text-xl font-semibold">{profile.name}</h3>
          <p className="mb-3 break-words text-slate-500">{profile.organization_email}</p>
          <StatusBadge status={profile.status}>{profile.status_label}</StatusBadge>
          {profile.reviewed_at && <p className="mt-2 text-sm text-slate-500">Last reviewed {formatTime(profile.reviewed_at)}</p>}
        </div>
        <CompletionBar completion={profile.completion} />
      </section>
      <EmergencyCard values={profile.values} />
      {profile.status === "changes_requested" && (
        <p className="info-tile whitespace-pre-line">Waiting for corrections: {profile.hr_note}</p>
      )}
      {profile.status === "submitted" && permissions.review && mayAct && (
        <ReviewPanel profile={profile} onReviewed={setProfile} />
      )}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Profile sections">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            className={`presence-tab ${tab === id ? "presence-tab-active" : ""}`}
            type="button"
            aria-pressed={tab === id}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "personal" && <PersonalDetailsView profile={profile} />}
      {tab === "overview" && (editing ? (
        <EmploymentForm
          profile={profile}
          onCancel={() => setEditing(false)}
          onSaved={(result) => {
            setProfile(result);
            setEditing(false);
          }}
        />
      ) : (
        <EmployeeOverviewView
          profile={profile}
          employmentAction={canEdit && (
            <button className="button-secondary" type="button" onClick={() => setEditing(true)}>Edit employment</button>
          )}
        />
      ))}
      {tab === "history" && <History userId={userId} />}
    </div>
  );
}

/** HR directory of the profiles that employees maintain in My Details. */
export default function EmployeeProfilesPage({ permissions }) {
  const [filters, setFilters] = useState({ search: "", status: "" });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const latest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latest.current;
    setError("");
    try {
      const result = await api(`${PROFILES_URL}?${new URLSearchParams(filters)}`);
      if (request === latest.current) setData(result);
    } catch (requestError) {
      if (request === latest.current) setError(requestError.message);
    }
  }, [filters]);

  useEffect(() => {
    if (selectedId) return undefined;
    const timer = setTimeout(load, 250);
    return () => clearTimeout(timer);
  }, [load, selectedId]);

  return (
    <div className="space-y-6">
      <PageHeader
        icon="file"
        eyebrow="Administration"
        title="Employee Profiles"
        description="Review submitted information, track completion and maintain employment records."
      />
      {selectedId ? (
        <ProfileDetail key={selectedId} userId={selectedId} permissions={permissions} onBack={() => setSelectedId(null)} />
      ) : (
        <section className="panel space-y-5">
          <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_16rem]">
            <label className="field-label">
              Search employees
              <input
                className="field-input"
                type="search"
                placeholder="Name, email, employee ID, department or designation"
                value={filters.search}
                onChange={(event) => setFilters({ ...filters, search: event.target.value })}
              />
            </label>
            <label className="field-label">
              Profile status
              <select className="field-input" value={filters.status} onChange={(event) => setFilters({ ...filters, status: event.target.value })}>
                <option value="">All statuses</option>
                {(data?.statuses || []).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </div>
          {error && <p className="error-message" role="alert">{error}</p>}
          {!data && !error && <Skeleton label="Loading employees…" rows={5} />}
          {data && (
            <div className="overflow-x-auto">
              <table className="data-table w-full min-w-[760px] text-left text-sm">
                <thead><tr><th>Employee</th><th>Employee ID</th><th>Department</th><th>Designation</th><th>Completion</th><th>Status</th><th><span className="sr-only">Action</span></th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <span className="block font-semibold">{row.name}</span>
                        <span className="text-slate-500">{row.email}{!row.is_active && " · Inactive"}</span>
                      </td>
                      <td>{row.employee_id || "—"}</td>
                      <td>{row.department || "—"}</td>
                      <td>{row.designation || "—"}</td>
                      <td>{row.percent}%</td>
                      <td><StatusBadge status={row.status}>{row.status_label}</StatusBadge></td>
                      <td>
                        <button className="button-small" type="button" aria-label={`Open ${row.name}`} onClick={() => setSelectedId(row.id)}>
                          {row.status === "submitted" ? "Review" : "View"}
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.results.length === 0 && <tr><td className="text-slate-500" colSpan="7">No employees match your search.</td></tr>}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import Icon from "../components/Icon.jsx";
import PageHeader from "../components/PageHeader.jsx";
import ProfileForm from "../components/ProfileForm.jsx";
import { CompletionBar, EmployeeOverviewView, PersonalDetailsView } from "../components/ProfileSections.jsx";
import Skeleton from "../components/Skeleton.jsx";
import StatusBadge from "../components/StatusBadge.jsx";

const areas = [
  {
    id: "personal",
    title: "Personal Details",
    icon: "user",
    description: "Family, addresses, contacts, identification, education, work experience and training.",
  },
  {
    id: "overview",
    title: "Employee Overview",
    icon: "briefcase",
    description: "Employee ID, department, designation, joining date, email, PAN and bank details.",
  },
];

const statusText = {
  draft: "Your profile is saved as a draft. Complete it and submit it to HR for review.",
  submitted: "HR is reviewing your profile. You will be notified of the result.",
  approved: "HR has approved your profile.",
  changes_requested: "HR has asked you to correct some information.",
};

const editLabels = { draft: "Continue Completing Profile", changes_requested: "Update Information" };

export default function MyDetailsPage({ onSaved = () => {} }) {
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [area, setArea] = useState(null);
  // The section the form opens at, or null while the form is closed.
  const [formSection, setFormSection] = useState(null);

  const load = useCallback(async () => {
    setError("");
    try {
      setProfile(await api("/api/accounts/me/details/"));
    } catch (requestError) {
      setError(requestError.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function saved(result, keepOpenAt = null) {
    setProfile(result);
    if (keepOpenAt) setFormSection(keepOpenAt);
    onSaved({ first_name: result.values.first_name, last_name: result.values.last_name });
  }

  function edit() {
    const wanted = area || profile.completion.missing[0]?.section;
    const section = profile.sections.find((item) => item.area === wanted || item.id === wanted);
    setFormSection((section || profile.sections[0]).id);
  }

  const showForm = profile && (!profile.saved || formSection);
  const editLabel = editLabels[profile?.status] || "Edit";

  return (
    <div className="space-y-6">
      <PageHeader
        icon="user"
        eyebrow="Your profile"
        title="My Details"
        description={profile && !profile.saved
          ? "Welcome. Please complete your employee information. You can save a draft and continue later."
          : "Your personal details and employee overview."}
      />

      {error && <p className="error-message" role="alert">{error}</p>}
      {!profile && (error
        ? <button className="button-small" type="button" onClick={load}>Try again</button>
        : <Skeleton className="panel" label="Loading your details…" rows={5} />)}

      {profile?.status === "changes_requested" && (
        <section className="rounded-2xl border border-l-4 border-warning/40 bg-warning-soft p-5 text-warning" role="status">
          <h3 className="flex items-center gap-2 font-semibold"><Icon name="alert" /> Corrections requested by HR</h3>
          <p className="mt-2 whitespace-pre-line break-words">{profile.hr_note}</p>
        </section>
      )}

      {showForm && ["submitted", "approved"].includes(profile.status) && (
        <p className="info-tile text-sm text-slate-700">
          Saving a change returns your profile to draft. Submit it again so that HR can review the change.
        </p>
      )}

      {showForm && (
        <ProfileForm
          profile={profile}
          startSection={formSection}
          onSaved={saved}
          onClose={() => setFormSection(null)}
        />
      )}

      {profile && !showForm && (
        <>
          <section className="panel grid items-center gap-5 lg:grid-cols-[minmax(0,1fr)_20rem_auto]">
            <div>
              <StatusBadge status={profile.status}>{profile.status_label}</StatusBadge>
              <p className="mt-2 text-slate-600">{statusText[profile.status]}</p>
            </div>
            <CompletionBar completion={profile.completion} />
            <button className="button-primary" type="button" onClick={edit}>{editLabel}</button>
          </section>

          <div className="grid gap-5 md:grid-cols-2">
            {areas.map((item) => (
              <button
                key={item.id}
                className={`panel flex items-start gap-4 text-left hover:border-brand hover:shadow-raised ${area === item.id ? "border-brand ring-2 ring-brand/30" : ""}`}
                type="button"
                aria-expanded={area === item.id}
                onClick={() => setArea(area === item.id ? null : item.id)}
              >
                <span className="confirm-icon"><Icon name={item.icon} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block text-lg font-semibold">{item.title}</span>
                  <span className="mt-1 block text-sm text-slate-600">{item.description}</span>
                </span>
                <Icon name={area === item.id ? "chevron-down" : "chevron-right"} />
              </button>
            ))}
          </div>

          {area === "personal" && <PersonalDetailsView profile={profile} />}
          {area === "overview" && <EmployeeOverviewView profile={profile} />}
        </>
      )}
    </div>
  );
}

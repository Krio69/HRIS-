import { displayValue, isVisible } from "../profileFields.js";
import Icon from "./Icon.jsx";

/** Split a section's fields into runs that share a group heading. */
export function groupFields(fields) {
  const groups = [];
  fields.forEach((field) => {
    const last = groups[groups.length - 1];
    if (last && last.title === field.group) last.fields.push(field);
    else groups.push({ title: field.group, fields: [field] });
  });
  return groups;
}

export function DetailList({ items }) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {items.map(({ label, value }) => (
        <div className="info-tile min-w-0" key={label}>
          <dt className="text-sm text-slate-500">{label}</dt>
          <dd className="mt-1 whitespace-pre-line break-words font-semibold">{value || "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SectionCard({ title, icon, sensitive = false, action, children }) {
  return (
    <section className="panel space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="flex items-center gap-3 text-lg font-semibold">
          <span className="confirm-icon"><Icon name={icon} /></span>
          {title}
        </h3>
        <div className="flex flex-wrap items-center gap-3">
          {sensitive && <span className="badge badge-accent"><Icon name="shield" className="h-4 w-4" /> Restricted</span>}
          {action}
        </div>
      </div>
      {children}
    </section>
  );
}

const fieldItems = (fields, values) => fields
  .filter((field) => isVisible(field, values) || values[field.name])
  .map((field) => ({ label: field.label, value: displayValue(field, values[field.name]) }));

function SectionBody({ section, values, organizationEmail }) {
  if (section.entries) {
    const entries = values[section.entries] || [];
    if (entries.length === 0) return <p className="text-slate-500">Nothing added yet.</p>;
    return entries.map((entry, index) => (
      <div className="space-y-3" key={index}>
        <h4 className="font-semibold text-navy">
          {entry.title || entry.position || entry.degree_name || entry.name || `${section.item} ${index + 1}`}
        </h4>
        <DetailList items={fieldItems(section.fields, entry)} />
      </div>
    ));
  }
  return groupFields(section.fields).map((group) => {
    const items = fieldItems(group.fields, values);
    if (items.length === 0) return null;
    if (group.title === "Official contact") items.push({ label: "Official email", value: organizationEmail });
    return (
      <div className="space-y-3" key={group.title || section.id}>
        {group.title && <h4 className="font-semibold text-navy">{group.title}</h4>}
        <DetailList items={items} />
      </div>
    );
  });
}

function SavedSections({ profile, area }) {
  return profile.sections
    .filter((section) => section.area === area)
    .map((section) => (
      <SectionCard key={section.id} title={section.title} icon={section.icon} sensitive={section.sensitive}>
        <SectionBody section={section} values={profile.values} organizationEmail={profile.organization_email} />
      </SectionCard>
    ));
}

export function PersonalDetailsView({ profile }) {
  return <div className="space-y-5"><SavedSections profile={profile} area="personal" /></div>;
}

export function EmployeeOverviewView({ profile, employmentAction }) {
  const { employment, values } = profile;
  const name = [values.first_name, values.middle_name, values.last_name].filter(Boolean).join(" ");
  return (
    <div className="space-y-5">
      <SectionCard title="Employment information" icon="briefcase" action={employmentAction}>
        <DetailList items={[
          { label: "Employee ID", value: employment.employee_id },
          { label: "Name", value: name },
          { label: "Department", value: employment.department?.name },
          { label: "Designation", value: employment.designation?.name },
          { label: "Date of joining (AD)", value: employment.started_on },
          { label: "Employee type", value: employment.employee_type_label },
          { label: "Employment status", value: employment.employment_status_label },
        ]} />
        <p className="text-sm text-slate-500">Employment information is maintained by HR.</p>
      </SectionCard>
      <SectionCard title="Contact and email" icon="phone">
        <DetailList items={[
          { label: "Contact no.", value: values.contact_number },
          { label: "Personal email", value: values.personal_email },
          { label: "Official email", value: profile.organization_email },
          {
            label: "Emergency contacts",
            value: (values.emergency_contacts || [])
              .map((contact) => [contact.name, contact.relation, contact.phone].filter(Boolean).join(" · "))
              .join("\n"),
          },
        ]} />
      </SectionCard>
      <SavedSections profile={profile} area="overview" />
      {profile.sensitive_hidden && (
        <p className="info-tile text-sm text-slate-600">PAN, bank and identification details are hidden for your role.</p>
      )}
    </div>
  );
}

export function CompletionBar({ completion }) {
  return (
    <div>
      <div className="flex justify-between gap-3 text-sm font-semibold">
        <span>Profile completion</span>
        <span>{completion.percent}%</span>
      </div>
      <div
        className="stat-brand mt-2 h-2.5 overflow-hidden rounded-full bg-slate-200"
        role="progressbar"
        aria-label="Profile completion"
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow={completion.percent}
      >
        <span className="block h-full rounded-full bg-brand" style={{ width: `${completion.percent}%` }} />
      </div>
      <p className="mt-2 text-sm text-slate-500">
        {completion.completed} of {completion.required} required fields completed
      </p>
    </div>
  );
}

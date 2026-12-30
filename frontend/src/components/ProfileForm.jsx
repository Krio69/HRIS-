import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import Icon from "./Icon.jsx";
import { CompletionBar, SectionCard, groupFields } from "./ProfileSections.jsx";
import { confirmAction } from "./dialogs.js";

const DETAILS_URL = "/api/accounts/me/details/";
const inputTypes = { email: "email", phone: "tel", date: "date" };
const hints = { bs_date: "YYYY-MM-DD", year: "YYYY", pan: "9 digits" };

function Field({ field, id, value, error, onChange }) {
  const attributes = {
    id,
    className: "field-input",
    value: value || "",
    "aria-invalid": Boolean(error),
    "aria-describedby": error ? `${id}-error` : undefined,
    onChange: (event) => onChange(event.target.value),
  };
  return (
    <div className={`field-label ${field.type === "textarea" ? "sm:col-span-2 xl:col-span-3" : ""}`}>
      <label htmlFor={id}>
        {field.label}{field.required && <span className="text-danger"> *</span>}
      </label>
      {field.type === "choice" && (
        <select {...attributes}>
          <option value="">Select…</option>
          {field.choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
        </select>
      )}
      {field.type === "textarea" && <textarea {...attributes} rows="4" maxLength={field.max_length} />}
      {!["choice", "textarea"].includes(field.type) && (
        <input
          {...attributes}
          type={inputTypes[field.type] || "text"}
          inputMode={["number", "year", "pan"].includes(field.type) ? "numeric" : undefined}
          maxLength={field.type === "date" ? undefined : field.max_length}
          placeholder={hints[field.type]}
        />
      )}
      {error && <span className="text-sm font-normal text-danger" id={`${id}-error`}>{error}</span>}
    </div>
  );
}

function EntryList({ section, entries, errors, onChange }) {
  const update = (index, name, value) => onChange(
    entries.map((entry, position) => (position === index ? { ...entry, [name]: value } : entry)),
  );
  return (
    <div className="space-y-4">
      {errors?.length > 0 && (
        <ul className="error-message" role="alert">{errors.map((message) => <li key={message}>{message}</li>)}</ul>
      )}
      {entries.length === 0 && <p className="info-tile text-slate-600">Nothing added yet.</p>}
      {entries.map((entry, index) => (
        <fieldset className="info-tile" key={index}>
          <legend className="sr-only">{section.title}, entry {index + 1}</legend>
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="font-semibold text-navy">Entry {index + 1}</p>
            <button
              className="button-small text-danger"
              type="button"
              aria-label={`Remove entry ${index + 1}`}
              onClick={() => onChange(entries.filter((_, position) => position !== index))}
            >
              Remove
            </button>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {section.fields.map((field) => (
              <Field
                key={field.name}
                field={field}
                id={`${section.id}-${index}-${field.name}`}
                value={entry[field.name]}
                onChange={(value) => update(index, field.name, value)}
              />
            ))}
          </div>
        </fieldset>
      ))}
      <button className="button-secondary" type="button" onClick={() => onChange([...entries, {}])}>
        + Add {section.title.toLowerCase()}
      </button>
    </div>
  );
}

/** The complete employee form, shown one section at a time. Partial drafts can be saved. */
export default function ProfileForm({ profile, startSection, onSaved, onClose }) {
  const { sections } = profile;
  const [values, setValues] = useState(profile.values);
  const [completion, setCompletion] = useState(profile.completion);
  const [activeId, setActiveId] = useState(startSection || sections[0].id);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [showMissing, setShowMissing] = useState(false);
  const topRef = useRef(null);

  const position = sections.findIndex((section) => section.id === activeId);
  const active = sections[position];
  const missingIn = (id) => completion.missing.filter((item) => item.section === id).length;
  const missingHere = completion.missing.filter((item) => item.section === activeId);
  const hasErrors = (section) => (section.entries
    ? Boolean(fieldErrors[section.entries])
    : section.fields.some((field) => fieldErrors[field.name]));

  useEffect(() => {
    if (!dirty) return undefined;
    const warn = (event) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function open(id) {
    setActiveId(id);
    topRef.current?.scrollIntoView?.({ block: "start" });
  }

  function change(name, value) {
    setValues((current) => ({ ...current, [name]: value }));
    setFieldErrors(({ [name]: _cleared, ...others }) => others);
    setDirty(true);
  }

  function copyPermanentAddress() {
    const copied = Object.keys(values)
      .filter((name) => name.startsWith("permanent_"))
      .map((name) => [name.replace("permanent_", "temporary_"), values[name]]);
    setValues((current) => ({ ...current, ...Object.fromEntries(copied) }));
    setDirty(true);
  }

  async function save(submit) {
    setBusy(submit ? "submit" : "draft");
    setError("");
    setFieldErrors({});
    try {
      const saved = await api(DETAILS_URL, {
        method: "PUT",
        body: JSON.stringify(values),
        successToast: submit ? undefined : "Your draft has been saved.",
      });
      setValues(saved.values);
      setCompletion(saved.completion);
      setDirty(false);
      if (!submit) {
        onSaved(saved);
        onClose();
        return;
      }
      // Saved but not yet submitted: keep the form open in case something is missing or fails.
      onSaved(saved, activeId);
      if (saved.completion.missing.length > 0) {
        setShowMissing(true);
        setError("Your draft is saved, but some required information is still missing.");
        open(saved.completion.missing[0].section);
        return;
      }
      onSaved(await api(`${DETAILS_URL}submit/`, {
        method: "POST",
        successToast: "Your profile was submitted for review.",
      }));
      onClose();
    } catch (requestError) {
      const errors = requestError.fields || {};
      const invalid = sections.find((section) => (section.entries
        ? errors[section.entries]
        : section.fields.some((field) => errors[field.name])));
      setFieldErrors(errors);
      setError(invalid ? "Nothing was saved. Correct the highlighted information and try again." : requestError.message);
      if (invalid) open(invalid.id);
    } finally {
      setBusy("");
    }
  }

  async function close() {
    if (dirty && !(await confirmAction({
      title: "Leave without saving?",
      message: "The changes you made since your last save will be lost.",
      confirmLabel: "Leave form",
      danger: true,
    }))) return;
    onClose();
  }

  return (
    <form
      className="grid items-start gap-5 lg:grid-cols-[17rem_minmax(0,1fr)]"
      noValidate
      onSubmit={(event) => event.preventDefault()}
    >
      <aside className="panel space-y-5 lg:sticky lg:top-24">
        <CompletionBar completion={completion} />
        <nav aria-label="Form sections">
          <ol className="grid gap-1 sm:grid-cols-2 lg:grid-cols-1">
            {sections.map((section, index) => (
              <li key={section.id}>
                <button
                  className={`flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm font-semibold ${
                    section.id === activeId ? "bg-navy text-white" : "text-slate-700 hover:bg-brand-soft"
                  }`}
                  type="button"
                  aria-current={section.id === activeId ? "step" : undefined}
                  onClick={() => open(section.id)}
                >
                  <Icon name={section.icon} />
                  <span className="flex-1">{index + 1}. {section.title}</span>
                  {hasErrors(section) ? (
                    <span className="badge badge-danger">Fix</span>
                  ) : missingIn(section.id) > 0 ? (
                    <span className="badge badge-warning" title="Required fields missing">
                      {missingIn(section.id)}<span className="sr-only"> required missing</span>
                    </span>
                  ) : null}
                </button>
              </li>
            ))}
          </ol>
        </nav>
      </aside>

      <div className="min-w-0 scroll-mt-24 space-y-5" ref={topRef}>
        {error && <p className="error-message" role="alert">{error}</p>}
        <SectionCard title={active.title} icon={active.icon} sensitive={active.sensitive}>
          {active.note && <p className="text-sm text-slate-600">{active.note}</p>}
          {showMissing && missingHere.length > 0 && (
            <p className="rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning">
              <strong>Still required here:</strong> {missingHere.map((item) => item.label).join(", ")}
            </p>
          )}
          {active.entries ? (
            <EntryList
              section={active}
              entries={values[active.entries]}
              errors={fieldErrors[active.entries]}
              onChange={(entries) => change(active.entries, entries)}
            />
          ) : groupFields(active.fields).map((group) => (
            <fieldset key={group.title || active.id}>
              <legend className={group.title ? "mb-3 font-semibold text-navy" : "sr-only"}>{group.title || active.title}</legend>
              {group.title === "Temporary address" && (
                <button className="button-small mb-4" type="button" onClick={copyPermanentAddress}>
                  Copy from permanent address
                </button>
              )}
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {group.fields.map((field) => (
                  <Field
                    key={field.name}
                    field={field}
                    id={`profile-${field.name}`}
                    value={values[field.name]}
                    error={fieldErrors[field.name]?.[0]}
                    onChange={(value) => change(field.name, value)}
                  />
                ))}
                {group.title === "Official contact" && (
                  <label className="field-label">
                    Official email
                    <input className="field-input bg-slate-100" value={profile.organization_email} readOnly />
                    <span className="text-xs font-normal text-slate-500">This is your sign-in email and cannot be changed here.</span>
                  </label>
                )}
              </div>
            </fieldset>
          ))}
          <div className="flex justify-between gap-3 border-t border-line pt-4">
            <button className="button-small" type="button" disabled={position === 0} onClick={() => open(sections[position - 1].id)}>Previous</button>
            <button className="button-small" type="button" disabled={position === sections.length - 1} onClick={() => open(sections[position + 1].id)}>Next section</button>
          </div>
        </SectionCard>

        <div className="panel flex flex-wrap items-center gap-3">
          <button className="button-primary" type="button" disabled={Boolean(busy)} onClick={() => save(true)}>
            {busy === "submit" ? "Submitting…" : "Submit for Review"}
          </button>
          <button className="button-secondary" type="button" disabled={Boolean(busy)} onClick={() => save(false)}>
            {busy === "draft" ? "Saving…" : "Save Draft"}
          </button>
          {profile.saved && (
            <button className="button-small" type="button" disabled={Boolean(busy)} onClick={close}>Back to My Details</button>
          )}
          <p className="text-sm text-slate-500">Fields marked * are required before you submit. A draft can be incomplete.</p>
        </div>
      </div>
    </form>
  );
}

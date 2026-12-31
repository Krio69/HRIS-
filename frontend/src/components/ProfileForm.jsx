import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import {
  NEPAL, YES, adToBs, bsToAd, holds, isRequired, isVisible, withDefaults, yearLabel,
} from "../profileFields.js";
import BsDatePicker from "./BsDatePicker.jsx";
import Combobox from "./Combobox.jsx";
import Icon from "./Icon.jsx";
import { CompletionBar, SectionCard, groupFields } from "./ProfileSections.jsx";
import { confirmAction } from "./dialogs.js";

const DETAILS_URL = "/api/accounts/me/details/";
const FIRST_PASSED_YEAR = 2040;
const inputTypes = { email: "email", phone: "tel", date: "date" };
const hints = { pan: "9 digits", national_id: "123-456-789-0" };
const abroadLabels = { province: "State / province", district: "District / county", municipality: "City / town" };
const ADDRESS = /^(permanent|temporary)_(country|province|district)$/;
const addressParts = ["country", "province", "district", "municipality", "ward_no"];

/** The answers a field accepts, or null when it is not a list. */
function listFor(field, values, options) {
  if (field.type === "bs_year") {
    const latest = options?.bs_year || 0;
    return Array.from({ length: Math.max(0, latest - FIRST_PASSED_YEAR + 1) }, (_, index) => String(latest - index));
  }
  if (["select", "search", "suggest"].includes(field.type)) {
    return field.source ? options?.[field.source] : field.choices;
  }
  if (!abroadLabels[field.type]) return null;
  const answer = (part) => values[field.name.replace(field.type, part)];
  if ((answer("country") || NEPAL) !== NEPAL) return null;
  const provinces = options?.places;
  if (field.type === "province") return provinces && Object.keys(provinces);
  const districts = provinces?.[answer("province")] || {};
  return field.type === "district" ? Object.keys(districts) : districts[answer("district")] || [];
}

function Field({ field, id, values, options, error, onChange }) {
  const value = values[field.name] || "";
  const list = listFor(field, values, options);
  const label = list === null && abroadLabels[field.type] ? abroadLabels[field.type] : field.label;
  // An answer saved before these lists existed stays visible until a listed one is chosen.
  const outdated = list?.length > 0 && value && field.type !== "suggest" && !list.includes(value)
    && field.type !== "bs_year";
  const attributes = {
    id,
    "aria-invalid": Boolean(error || outdated),
    "aria-describedby": error || outdated ? `${id}-error` : undefined,
  };
  const input = { ...attributes, className: "field-input", value, onChange: (event) => onChange(event.target.value) };
  const waitingFor = { district: "province", municipality: "district" }[field.type];
  let control;
  if (field.type === "checkbox") {
    return (
      <label className="flex items-center gap-3 text-sm font-semibold sm:col-span-2 xl:col-span-3">
        <input
          {...attributes}
          type="checkbox"
          checked={value === YES}
          onChange={(event) => onChange(event.target.checked ? YES : "")}
        />
        {field.label}
      </label>
    );
  }
  if (["select", "bs_year"].includes(field.type) || (field.type === "province" && list !== null)) {
    const choices = list || [];
    control = (
      <select {...input}>
        <option value="">Select…</option>
        {(value && !choices.includes(value) ? [value, ...choices] : choices).map((choice) => (
          <option key={choice} value={choice}>{field.type === "bs_year" ? yearLabel(choice) : choice}</option>
        ))}
      </select>
    );
  } else if (list !== null) {
    control = waitingFor && !list?.length && !value ? (
      <input {...input} disabled placeholder={`Choose the ${waitingFor} first`} />
    ) : (
      <Combobox
        {...attributes}
        value={value}
        options={list || []}
        allowOther={field.type === "suggest"}
        onChange={onChange}
      />
    );
  } else if (field.type === "bs_date") {
    control = (
      <BsDatePicker
        {...attributes}
        label={field.label}
        value={value}
        months={options?.bs_months}
        lastYear={options?.bs_year}
        onChange={onChange}
      />
    );
  } else if (field.type === "textarea") {
    control = <textarea {...input} rows="4" maxLength={field.max_length} />;
  } else {
    control = (
      <input
        {...input}
        type={inputTypes[field.type] || "text"}
        inputMode={["number", "pan"].includes(field.type) ? "numeric" : undefined}
        maxLength={field.type === "date" ? undefined : field.max_length}
        placeholder={hints[field.type]}
      />
    );
  }
  return (
    <div className={`field-label ${field.type === "textarea" ? "sm:col-span-2 xl:col-span-3" : ""}`}>
      <label htmlFor={id}>
        {label}{isRequired(field, values) && <span className="text-danger"> *</span>}
      </label>
      {control}
      {(error || outdated) && (
        <span className="text-sm font-normal text-danger" id={`${id}-error`}>
          {error || "This saved answer is not on the list. Please choose again."}
        </span>
      )}
    </div>
  );
}

function EntryList({ section, entries, errors, options, onChange }) {
  const blank = () => withDefaults(section.fields, {});
  const minimum = section.min_entries || 0;
  // Always offer the required number of entries; the server drops the ones left blank.
  const rows = [...entries, ...Array.from({ length: Math.max(0, minimum - entries.length) }, blank)];
  const update = (index, name, value) => onChange(
    rows.map((entry, position) => (position === index ? { ...entry, [name]: value } : entry)),
  );
  return (
    <div className="space-y-4">
      {errors?.length > 0 && (
        <ul className="error-message" role="alert">{errors.map((message) => <li key={message}>{message}</li>)}</ul>
      )}
      {rows.length === 0 && <p className="info-tile text-slate-600">Nothing added yet.</p>}
      {rows.map((entry, index) => (
        <fieldset className="info-tile" key={index}>
          <legend className="sr-only">{section.item} {index + 1}</legend>
          <div className="mb-3 flex min-h-11 items-center justify-between gap-3">
            <p className="font-semibold text-navy">{section.item} {index + 1}</p>
            {rows.length > minimum && (
              <button
                className="button-small text-danger"
                type="button"
                aria-label={`Remove entry ${index + 1}`}
                onClick={() => onChange(rows.filter((_, position) => position !== index))}
              >
                Remove
              </button>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {section.fields.filter((field) => isVisible(field, entry)).map((field) => (
              <Field
                key={field.name}
                field={field}
                id={`${section.id}-${index}-${field.name}`}
                values={entry}
                options={options}
                onChange={(value) => update(index, field.name, value)}
              />
            ))}
          </div>
        </fieldset>
      ))}
      <button className="button-secondary" type="button" onClick={() => onChange([...rows, blank()])}>
        + Add {rows.length > 0 ? "another " : ""}{section.item.toLowerCase()}
      </button>
    </div>
  );
}

/** One titled group. Groups that rarely apply, such as a Nepali's passport, start folded. */
function FieldGroup({ group, title, values, hasError, children }) {
  const { collapsed_if: collapsedIf } = group.fields[0];
  const [startOpen] = useState(() => group.fields.some((field) => values[field.name]));
  if (collapsedIf && holds(collapsedIf, values)) {
    return (
      <details className="rounded-lg border border-line p-4" open={startOpen || hasError || undefined}>
        <summary className="cursor-pointer font-semibold text-navy">{title} (optional)</summary>
        <div className="mt-4">{children}</div>
      </details>
    );
  }
  return (
    <fieldset>
      <legend className={group.title ? "mb-3 font-semibold text-navy" : "sr-only"}>{title}</legend>
      {children}
    </fieldset>
  );
}

/** The complete employee form, shown one section at a time. Partial drafts can be saved. */
export default function ProfileForm({ profile, startSection, onSaved, onClose }) {
  const { sections } = profile;
  const fillIn = (saved) => withDefaults(
    sections.filter((section) => !section.entries).flatMap((section) => section.fields), saved,
  );
  const [values, setValues] = useState(() => fillIn(profile.values));
  const [options, setOptions] = useState(null);
  const [optionsError, setOptionsError] = useState("");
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

  const loadOptions = useCallback(async () => {
    setOptionsError("");
    try {
      setOptions(await api(`${DETAILS_URL}options/`));
    } catch (requestError) {
      setOptionsError(requestError.message);
    }
  }, []);

  useEffect(() => {
    loadOptions();
  }, [loadOptions]);

  function open(id) {
    setActiveId(id);
    topRef.current?.scrollIntoView?.({ block: "start" });
  }

  function change(name, value, field = {}) {
    const changes = { [name]: value };
    if (field.linked) {
      changes[field.linked] = field.type === "bs_date"
        ? bsToAd(value, options?.bs_months)
        : adToBs(value, options?.bs_months);
    }
    // A new country, province or district makes the parts below it wrong.
    const [, prefix, part] = name.match(ADDRESS) || [];
    if (part) {
      addressParts.slice(addressParts.indexOf(part) + 1).forEach((below) => { changes[`${prefix}_${below}`] = ""; });
    }
    setValues((current) => {
      if (name === "temporary_same") {
        Object.keys(current).filter((key) => key.startsWith("permanent_")).forEach((key) => {
          changes[key.replace("permanent_", "temporary_")] = current[key];
        });
      }
      return { ...current, ...changes };
    });
    setFieldErrors((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !(key in changes))));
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
      setValues(fillIn(saved.values));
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
        {optionsError && (
          <p className="error-message flex flex-wrap items-center gap-3" role="alert">
            The dropdown lists could not be loaded. {optionsError}
            <button className="button-small" type="button" onClick={loadOptions}>Try again</button>
          </p>
        )}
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
              options={options}
              onChange={(entries) => change(active.entries, entries)}
            />
          ) : groupFields(active.fields.filter((field) => isVisible(field, values))).map((group) => (
            <FieldGroup
              key={group.title || active.id}
              group={group}
              title={group.title || active.title}
              values={values}
              hasError={group.fields.some((field) => fieldErrors[field.name])}
            >
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {group.fields.map((field) => (
                  <Field
                    key={field.name}
                    field={field}
                    id={`profile-${field.name}`}
                    values={values}
                    options={options}
                    error={fieldErrors[field.name]?.[0]}
                    onChange={(value) => change(field.name, value, field)}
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
            </FieldGroup>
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

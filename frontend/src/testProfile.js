/** A small profile response for tests; the real one has the same shape and more fields. */
const field = (name, label, type = "text", extra = {}) => ({
  name, label, type, group: "", required: false, max_length: 150, choices: [], ...extra,
});

export const profileResponse = {
  saved: true,
  status: "draft",
  status_label: "Draft",
  hr_note: "",
  submitted_at: null,
  reviewed_at: null,
  organization_email: "asha@example.test",
  completion: { percent: 100, completed: 2, required: 2, missing: [] },
  sensitive_hidden: false,
  sections: [
    { id: "personal", title: "Personal information", icon: "user", area: "personal", note: "", sensitive: false, entries: "", fields: [field("first_name", "First name"), field("last_name", "Last name")] },
    { id: "contact", title: "Contact", icon: "phone", area: "personal", note: "", sensitive: false, entries: "", fields: [field("contact_number", "Mobile no.", "phone", { required: true })] },
    { id: "education", title: "Education", icon: "award", area: "personal", note: "", sensitive: false, entries: "education", item: "Education", min_entries: 1, fields: [field("degree_name", "Degree name")] },
    { id: "finance", title: "PAN and bank details", icon: "file", area: "overview", note: "", sensitive: true, entries: "", fields: [field("pan_number", "PAN", "pan")] },
  ],
  values: { first_name: "Asha", last_name: "Person", contact_number: "9800000000", personal_email: "home@example.test", education: [{ degree_name: "BBS" }], pan_number: "123456789" },
  employment: {
    has_record: true, employee_id: "NRS-1", department: { id: 1, name: "Audit" }, designation: null,
    started_on: "2026-01-05", employee_type: "intern", employee_type_label: "Intern",
    employment_status: "probation", employment_status_label: "Probation",
  },
};

export const startsWith = (container, text) => (
  [...container.querySelectorAll("button")].find((item) => item.textContent.startsWith(text))
);

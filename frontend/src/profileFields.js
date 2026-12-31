/** Rules shared by the profile form and the read-only view. The server applies the same ones. */

export const NEPAL = "Nepal";
export const YES = "Yes";
export const MONTHS = [
  "Baisakh", "Jestha", "Ashadh", "Shrawan", "Bhadra", "Ashoj",
  "Kartik", "Mangsir", "Poush", "Magh", "Falgun", "Chaitra",
];
const DAY = 86400000;
const FIRST_DAY = Date.UTC(1943, 3, 14); // 2000-01-01 BS
const two = (number) => String(number).padStart(2, "0");

export function holds(condition, values) {
  const actual = values[condition.field] || "";
  return condition.in ? condition.in.includes(actual) : !condition.not_in.includes(actual);
}

export const isVisible = (field, values) => (field.visible_if || []).every((condition) => holds(condition, values));

export const isRequired = (field, values) => (
  Boolean(field.required || (field.required_if && holds(field.required_if, values)))
);

export function withDefaults(fields, values) {
  const filled = { ...values };
  fields.forEach((field) => {
    if (field.default && !filled[field.name]) filled[field.name] = field.default;
  });
  return filled;
}

/** months is { year: [days in each month] }, from the server. Returns "" when there is no such day. */
export function bsToAd(text, months) {
  const [year, month, day] = text.split("-").map(Number);
  if (!(day >= 1 && day <= months?.[year]?.[month - 1])) return "";
  let days = day - 1;
  Object.entries(months).forEach(([key, lengths]) => {
    if (Number(key) <= year) {
      days += lengths.slice(0, Number(key) === year ? month - 1 : 12).reduce((sum, length) => sum + length, 0);
    }
  });
  return new Date(FIRST_DAY + days * DAY).toISOString().slice(0, 10);
}

export function adToBs(text, months) {
  let days = Math.round((Date.parse(text) - FIRST_DAY) / DAY);
  if (!(days >= 0)) return "";
  for (const year of Object.keys(months || {}).sort()) {
    for (const [index, length] of months[year].entries()) {
      if (days < length) return `${year}-${two(index + 1)}-${two(days + 1)}`;
      days -= length;
    }
  }
  return "";
}

// A BS year starts in mid-April, so most of it falls in the AD year 57 years earlier.
export const yearLabel = (year) => (year ? `${year} BS / ${year - 57} AD` : "");

export const displayValue = (field, value) => (field.type === "bs_year" ? yearLabel(value) : value);

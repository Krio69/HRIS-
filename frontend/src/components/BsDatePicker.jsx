import { useEffect, useState } from "react";
import { MONTHS } from "../profileFields.js";

const split = (value) => {
  const [year = "", month = "", day = ""] = (value || "").split("-");
  return { year, month, day };
};

/** Nepali date as year, month and day lists, so an impossible date cannot be chosen. */
export default function BsDatePicker({ id, label, value, months, lastYear, onChange, ...attributes }) {
  const [parts, setParts] = useState(split(value));

  useEffect(() => {
    // An empty value also arrives while the date is only partly chosen; keep that choice.
    setParts((current) => (
      value || (current.year && current.month && current.day) ? split(value) : current
    ));
  }, [value]);

  function change(part, chosen) {
    const next = { ...parts, [part]: chosen };
    const length = months?.[next.year]?.[Number(next.month) - 1];
    if (length && Number(next.day) > length) next.day = "";
    setParts(next);
    const complete = next.year && next.month && next.day;
    if (complete || value) onChange(complete ? `${next.year}-${next.month}-${next.day}` : "");
  }

  const years = Object.keys(months || {}).filter((year) => Number(year) <= lastYear).sort().reverse();
  const days = months?.[parts.year]?.[Number(parts.month) - 1] || 32;
  const number = (index) => String(index + 1).padStart(2, "0");
  const select = (part, name, options) => (
    <select
      {...attributes}
      id={part === "year" ? id : undefined}
      className="field-input"
      aria-label={`${label}, ${name.toLowerCase()}`}
      value={parts[part]}
      onChange={(event) => change(part, event.target.value)}
    >
      <option value="">{name}</option>
      {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
  );
  return (
    <div className="bs-date">
      {select("year", "Year", years.map((year) => [year, year]))}
      {select("month", "Month", MONTHS.map((name, index) => [number(index), name]))}
      {select("day", "Day", Array.from({ length: days }, (_, index) => [number(index), number(index)]))}
    </div>
  );
}

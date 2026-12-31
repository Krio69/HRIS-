import { useEffect, useId, useRef, useState } from "react";
import Icon from "./Icon.jsx";

const normal = (text) => text.trim().toLowerCase();

/** A dropdown that filters as you type. allowOther also accepts text that is not listed. */
export default function Combobox({ id, value, options, allowOther = false, onChange, ...attributes }) {
  const [text, setText] = useState(null); // What is being typed, or null when not editing.
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const listRef = useRef(null);

  const query = normal(text ?? "");
  const starts = options.filter((option) => normal(option).startsWith(query));
  const shown = query
    ? [...starts, ...options.filter((option) => !starts.includes(option) && normal(option).includes(query))]
    : options;

  useEffect(() => {
    if (open) listRef.current?.children[active]?.scrollIntoView?.({ block: "nearest" });
  }, [open, active]);

  function show() {
    setActive(Math.max(0, options.indexOf(value)));
    setOpen(true);
  }

  function choose(option) {
    setText(null);
    setOpen(false);
    if (option !== value) onChange(option);
  }

  /** Leaving the field keeps a listed match, or other text where allowed, and otherwise restores the answer. */
  function finish() {
    if (text !== null) {
      const typed = text.trim();
      const exact = options.find((option) => normal(option) === normal(typed));
      if (!typed || exact || allowOther) choose(exact || typed);
    }
    setText(null);
    setOpen(false);
  }

  function onKeyDown(event) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) show();
      else setActive((current) => Math.min(shown.length - 1, Math.max(0, current + (event.key === "ArrowDown" ? 1 : -1))));
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (open && shown[active] && (query || !allowOther || text === null)) choose(shown[active]);
      else finish();
    } else if (event.key === "Escape" && open) {
      event.stopPropagation();
      setText(null);
      setOpen(false);
    }
  }

  return (
    <div className="combobox">
      <input
        {...attributes}
        id={id}
        type="text"
        className="field-input"
        role="combobox"
        autoComplete="off"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && shown[active] ? `${listId}-${active}` : undefined}
        placeholder={allowOther ? "Choose or type…" : "Search or select…"}
        value={text ?? (value || "")}
        onFocus={(event) => event.target.select()}
        onClick={show}
        onChange={(event) => {
          setText(event.target.value);
          setActive(0);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
        onBlur={finish}
      />
      <Icon name="chevron-down" className="h-4 w-4" />
      {open && (
        <ul className="combobox-list" id={listId} role="listbox" ref={listRef}>
          {shown.map((option, index) => (
            <li
              key={option}
              id={`${listId}-${index}`}
              className={index === active ? "combobox-active" : undefined}
              role="option"
              aria-selected={option === value}
              // Keeps the focus in the input, so that blur does not close the list first.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(option)}
            >
              {option}
            </li>
          ))}
          {shown.length === 0 && (
            <li className="combobox-empty" role="presentation">
              {allowOther ? "Not in the list. It will be saved as typed." : "No match. Try another spelling."}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

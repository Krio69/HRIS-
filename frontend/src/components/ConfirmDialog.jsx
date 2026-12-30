import { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";

export default function ConfirmDialog() {
  const [request, setRequest] = useState(null);
  const [text, setText] = useState("");
  const dialogRef = useRef(null);

  useEffect(() => {
    function open(event) {
      setText("");
      setRequest(event.detail);
    }
    window.addEventListener("hris:confirm", open);
    return () => window.removeEventListener("hris:confirm", open);
  }, []);

  useEffect(() => {
    // The native dialog keeps keyboard focus inside and restores it on close.
    if (request) dialogRef.current?.showModal?.();
  }, [request]);

  if (!request) return null;

  function finish(confirmed) {
    if (request.inputLabel) request.resolve(confirmed ? text : null);
    else request.resolve(confirmed);
    dialogRef.current?.close?.();
    setRequest(null);
  }

  return (
    <dialog
      className="confirm-dialog"
      ref={dialogRef}
      aria-labelledby="confirm-title"
      aria-describedby="confirm-message"
      onCancel={(event) => {
        event.preventDefault();
        finish(false);
      }}
    >
      <form
        method="dialog"
        onSubmit={(event) => {
          event.preventDefault();
          finish(true);
        }}
      >
        <div className="flex gap-4">
          <span className={`confirm-icon ${request.danger ? "confirm-icon-danger" : ""}`}>
            <Icon name={request.danger ? "alert" : "check"} />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-semibold" id="confirm-title">{request.title}</h2>
            <p className="mt-1 text-sm text-slate-600" id="confirm-message">{request.message}</p>
            {request.inputLabel && (
              <label className="field-label mt-4">
                {request.inputLabel}
                <input className="field-input" value={text} onChange={(event) => setText(event.target.value)} />
              </label>
            )}
          </div>
        </div>
        <div className="mt-6 flex flex-wrap justify-end gap-3">
          <button className="button-secondary" type="button" onClick={() => finish(false)}>Go back</button>
          <button className={request.danger ? "button-danger" : "button-primary"} type="submit">{request.confirmLabel}</button>
        </div>
      </form>
    </dialog>
  );
}

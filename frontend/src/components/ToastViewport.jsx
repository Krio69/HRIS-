import { useEffect, useRef, useState } from "react";

const DISMISS_DELAY = 5000;
const EXIT_DELAY = 180;

export default function ToastViewport() {
  const [toasts, setToasts] = useState([]);
  const timers = useRef(new Map());

  useEffect(() => {
    function dismiss(id) {
      setToasts((current) => current.map((toast) => (
        toast.id === id ? { ...toast, leaving: true } : toast
      )));
      const timer = setTimeout(() => {
        setToasts((current) => current.filter((toast) => toast.id !== id));
        timers.current.delete(id);
      }, EXIT_DELAY);
      timers.current.set(id, timer);
    }

    function onToast(event) {
      const toast = event.detail;
      setToasts((current) => [...current, toast].slice(-4));
      const timer = setTimeout(() => dismiss(toast.id), DISMISS_DELAY);
      timers.current.set(toast.id, timer);
    }

    window.addEventListener("hris:toast", onToast);
    return () => {
      window.removeEventListener("hris:toast", onToast);
      timers.current.forEach(clearTimeout);
      timers.current.clear();
    };
  }, []);

  function closeToast(id) {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    setToasts((current) => current.map((toast) => (
      toast.id === id ? { ...toast, leaving: true } : toast
    )));
    const exitTimer = setTimeout(() => {
      setToasts((current) => current.filter((toast) => toast.id !== id));
      timers.current.delete(id);
    }, EXIT_DELAY);
    timers.current.set(id, exitTimer);
  }

  if (!toasts.length) return null;

  return (
    <div className="toast-viewport" aria-label="Notifications" aria-live="polite">
      {toasts.map((toast) => (
        <div
          className={`toast toast-${toast.type} ${toast.leaving ? "toast-leaving" : ""}`}
          key={toast.id}
          role={toast.type === "error" ? "alert" : "status"}
        >
          <span className="toast-indicator" aria-hidden="true" />
          <p>{toast.message}</p>
          <button
            type="button"
            className="toast-close"
            aria-label="Dismiss notification"
            onClick={() => closeToast(toast.id)}
          >
            ×
          </button>
        </div>
      ))}
    </div>
  );
}

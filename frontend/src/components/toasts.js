let nextToastId = 1;

export function notifyToast(message, type = "info") {
  if (typeof window === "undefined" || !message) return;
  window.dispatchEvent(new CustomEvent("hris:toast", {
    detail: {
      id: nextToastId++,
      message,
      type: ["success", "error", "warning", "info"].includes(type) ? type : "info",
    },
  }));
}

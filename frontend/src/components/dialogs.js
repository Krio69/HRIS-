/**
 * Ask for confirmation in the app's own dialog.
 * Resolves to true or false, or to the entered text or null when inputLabel is set.
 */
export function confirmAction(options) {
  return new Promise((resolve) => {
    window.dispatchEvent(new CustomEvent("hris:confirm", { detail: { ...options, resolve } }));
  });
}

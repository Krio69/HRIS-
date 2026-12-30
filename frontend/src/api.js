import { notifyToast } from "./components/toasts.js";

function csrfToken() {
  const csrfCookie = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="));
  return csrfCookie ? decodeURIComponent(csrfCookie.slice("csrftoken=".length)) : "";
}

export async function api(path, options = {}) {
  const { successToast, ...requestOptions } = options;
  const method = requestOptions.method || "GET";
  const headers = new Headers(requestOptions.headers || {});
  if (requestOptions.body && !(requestOptions.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase())) {
    headers.set("X-CSRFToken", csrfToken());
  }

  const response = await fetch(path, {
    ...requestOptions,
    method,
    headers,
    credentials: "include",
  });
  const responseText = response.status === 204 ? "" : await response.text();
  let payload = null;
  if (responseText) {
    try {
      payload = JSON.parse(responseText);
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    if (response.status >= 500) {
      throw new Error("The service is temporarily unavailable. Please try again later.");
    }
    const detail = payload?.detail;
    const fieldError = payload && typeof payload === "object"
      ? Object.values(payload).flat(Infinity).find((value) => typeof value === "string")
      : null;
    const message = Array.isArray(detail)
      ? detail.join(" ")
      : typeof detail === "string"
        ? detail
        : fieldError || "The request could not be completed.";
    // fields lets a form show each message beside the input it belongs to.
    throw Object.assign(new Error(message), { fields: payload });
  }
  if (successToast) notifyToast(successToast, "success");
  return payload;
}

export function getCsrfToken() {
  return api("/api/auth/csrf/");
}

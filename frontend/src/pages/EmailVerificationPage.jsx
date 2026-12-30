import { useState } from "react";
import { api, getCsrfToken } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";

export default function EmailVerificationPage() {
  const query = new URLSearchParams(window.location.search);
  const uid = query.get("uid") || "";
  const token = query.get("token") || "";
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function verify(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await getCsrfToken();
      const result = await api("/api/auth/email-verification/confirm/", {
        method: "POST",
        body: JSON.stringify({ uid, token }),
      });
      setMessage(result.detail);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <section className="panel w-full max-w-md">
        <BrandLogo className="mx-auto mb-5 h-24 w-24" />
        <p className="eyebrow">Email verification</p>
        <h1 className="mt-2 text-3xl font-semibold">Verify your email address</h1>
        <p className="mt-2 text-slate-600">Confirm your email so it can be used for secure password recovery.</p>
        <form className="mt-7 space-y-5" onSubmit={verify}>
          {message && <p className="success-message" role="status">{message}</p>}
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button-primary w-full" disabled={busy || !uid || !token || Boolean(message)} type="submit">
            {busy ? "Verifying…" : "Verify email"}
          </button>
        </form>
        <a className="mt-5 inline-block text-sm font-medium text-brand" href="/">Return to HRIS</a>
      </section>
    </main>
  );
}

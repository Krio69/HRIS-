import { useState } from "react";
import { api, getCsrfToken } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import ResetPasswordPage from "./ResetPasswordPage.jsx";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      await getCsrfToken();
      const result = await api("/api/auth/password-reset/request/", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(result.detail);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  if (message) {
    return <ResetPasswordPage initialEmail={email} notice={message} onRequestAgain={() => setMessage("")} />;
  }

  return (
    <main className="auth-screen">
      <section className="panel w-full max-w-md">
        <BrandLogo className="mx-auto mb-5 h-24 w-24" />
        <p className="eyebrow">Account recovery</p>
        <h1 className="mt-2 text-3xl font-semibold">Forgot password?</h1>
        <p className="mt-2 text-slate-600">Enter your organization email. If the account is eligible, recovery instructions may be sent to its registered email.</p>
        <form className="mt-7 space-y-5" onSubmit={submit}>
          <label className="field-label">
            Organization Email
            <input
              autoComplete="email"
              className="field-input"
              required
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button-primary w-full" disabled={busy} type="submit">
            {busy ? "Requesting…" : "Request recovery code"}
          </button>
        </form>
        <a className="button-secondary mt-3 w-full" href="/reset-password">I already have a code</a>
        <a className="mt-5 inline-block text-sm font-medium text-brand" href="/">Return to sign in</a>
      </section>
    </main>
  );
}

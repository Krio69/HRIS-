import { useState } from "react";
import { api, getCsrfToken } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import PasswordField from "../components/PasswordField.jsx";

// ForgotPasswordPage passes these after a code is requested; /reset-password opens the page without them.
export default function ResetPasswordPage({ initialEmail = "", notice = "", onRequestAgain }) {
  const [email, setEmail] = useState(initialEmail);
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (password !== confirmation) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await getCsrfToken();
      const result = await api("/api/auth/password-reset/confirm/", {
        method: "POST",
        body: JSON.stringify({ email, otp, new_password: password }),
      });
      setMessage(result.detail);
      setOtp("");
      setPassword("");
      setConfirmation("");
      window.setTimeout(() => window.location.assign("/"), 1500);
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
        <p className="eyebrow">Account recovery</p>
        <h1 className="mt-2 text-3xl font-semibold">Reset your password</h1>
        {notice && (
          <div className="mt-5 rounded-lg border-2 border-warning bg-warning-soft p-4 text-ink" role="status">
            <p className="text-lg font-semibold">Check your email for a 6-digit code</p>
            <p className="mt-1 text-sm">{notice} The code expires in 5 minutes. Check your spam folder too.</p>
          </div>
        )}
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
          <label className="field-label">
            Six-digit recovery code
            <input
              autoComplete="one-time-code"
              autoFocus={Boolean(notice)}
              className="field-input min-h-16 border-2 border-brand text-center text-3xl font-semibold tracking-[0.4em]"
              inputMode="numeric"
              maxLength="6"
              pattern="[0-9]{6}"
              required
              value={otp}
              onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))}
            />
          </label>
          <div className="field-label">
            <label htmlFor="reset-new-password">New password</label>
            <PasswordField
              id="reset-new-password"
              autoComplete="new-password"
              minLength="8"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </div>
          <div className="field-label">
            <label htmlFor="reset-confirm-password">Confirm new password</label>
            <PasswordField
              id="reset-confirm-password"
              autoComplete="new-password"
              required
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
            />
          </div>
          {message && <p className="success-message" role="status">{message}</p>}
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button-primary w-full" disabled={busy} type="submit">
            {busy ? "Updating…" : "Reset password"}
          </button>
        </form>
        {onRequestAgain && (
          <button className="button-secondary mt-3 w-full" disabled={busy} onClick={onRequestAgain} type="button">
            Didn't get it? Request a new code
          </button>
        )}
        <a className="mt-5 inline-block text-sm font-medium text-brand" href="/">Return to sign in</a>
      </section>
    </main>
  );
}

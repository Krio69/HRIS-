import { useState } from "react";
import { api } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import PasswordField from "../components/PasswordField.jsx";

export default function ChangePasswordPage({ user, onChanged }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    if (newPassword !== confirmation) {
      setError("The new passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const result = await api("/api/auth/change-password/", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      onChanged(result.user);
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
        <p className="eyebrow">First sign-in</p>
        <h1 className="mt-2 text-2xl font-semibold">Choose a new password</h1>
        <p className="mt-2 text-slate-600">For your security, replace the one-time password before continuing.</p>
        <form className="mt-7 space-y-5" onSubmit={submit}>
          <div className="field-label">
            <label htmlFor="current-password">Current password</label>
            <PasswordField id="current-password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} />
          </div>
          <div className="field-label">
            <label htmlFor="new-password">New password</label>
            <PasswordField id="new-password" autoComplete="new-password" minLength="8" required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
          </div>
          <div className="field-label">
            <label htmlFor="confirm-password">Confirm new password</label>
            <PasswordField id="confirm-password" autoComplete="new-password" required value={confirmation} onChange={(event) => setConfirmation(event.target.value)} />
          </div>
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button-primary w-full" disabled={busy} type="submit">
            {busy ? "Updating…" : "Update password"}
          </button>
        </form>
        <p className="sr-only">Signed in as {user.username}</p>
      </section>
    </main>
  );
}

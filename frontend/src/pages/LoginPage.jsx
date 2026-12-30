import { useState } from "react";
import { api, getCsrfToken } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import Credit from "../components/Credit.jsx";
import PasswordField from "../components/PasswordField.jsx";

export default function LoginPage({ onLogin, initialError = "" }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(initialError);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await getCsrfToken();
      const result = await api("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      onLogin(result.user);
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
        <p className="eyebrow">Employee work management</p>
        <h1 className="mt-2 text-3xl font-semibold">Sign in</h1>
        <p className="mt-2 text-slate-600">Sign in with your organization email and password.</p>
        <form className="mt-7 space-y-5" onSubmit={submit}>
          <label className="field-label">
            Organization Email
            <input
              autoComplete="email"
              className="field-input"
              inputMode="email"
              required
              type="text"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
            <span className="mt-1 block text-xs font-normal text-slate-500">
              Accounts that have not yet been assigned an organization email may continue using their existing username.
            </span>
          </label>
          <div className="field-label">
            <label htmlFor="login-password">Password</label>
            <PasswordField
              id="login-password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </div>
          {error && <p className="error-message" role="alert">{error}</p>}
          <button className="button-primary w-full" disabled={busy} type="submit">
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <a className="mt-5 inline-block text-sm font-medium text-brand" href="/forgot-password">Forgot Password?</a>
        <Credit className="mt-6 border-t border-line pt-4" />
      </section>
    </main>
  );
}

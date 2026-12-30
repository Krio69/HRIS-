import { useState } from "react";
import { api, getCsrfToken } from "../api.js";
import BrandLogo from "../components/BrandLogo.jsx";
import Credit from "../components/Credit.jsx";
import Icon from "../components/Icon.jsx";
import PasswordField from "../components/PasswordField.jsx";

const highlights = [
  ["calendar-check", "Attendance and leave", "Check in, apply for leave and follow each request."],
  ["target", "Plans and daily work", "Set monthly goals and record what you finish."],
  ["calendar", "Company calendar", "See Nepali dates and company holidays together."],
];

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
      <div className="grid w-full max-w-md items-center gap-16 lg:max-w-5xl lg:grid-cols-[minmax(0,1fr)_26rem]">
        <section className="hidden text-white lg:block" aria-label="About HRIS">
          <BrandLogo className="h-20 w-20" />
          <p className="mt-6 text-4xl font-semibold leading-tight">Your work day,<br />all in one place.</p>
          <ul className="mt-8 space-y-5">
            {highlights.map(([icon, title, text]) => (
              <li className="flex items-start gap-4" key={title}>
                <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-navy-light text-brand-bright"><Icon name={icon} /></span>
                <span><span className="block font-semibold">{title}</span><span className="text-sm text-slate-200">{text}</span></span>
              </li>
            ))}
          </ul>
        </section>
        <section className="panel w-full">
          <BrandLogo className="mx-auto mb-3 h-16 w-16 lg:hidden" />
          <p className="eyebrow">Employee work management</p>
          <h1 className="mt-1 text-3xl font-semibold">Sign in</h1>
          <p className="mt-1 text-slate-600">Sign in with your organization email and password.</p>
          <form className="mt-5 space-y-4" onSubmit={submit}>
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
          <a className="mt-4 inline-block text-sm font-medium text-brand" href="/forgot-password">Forgot Password?</a>
          <Credit className="mt-4 border-t border-line pt-3" />
        </section>
      </div>
    </main>
  );
}

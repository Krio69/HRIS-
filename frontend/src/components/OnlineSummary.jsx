import { useEffect, useState } from "react";
import { api } from "../api.js";
import Icon from "./Icon.jsx";

export default function OnlineSummary({ onOpen }) {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/presence/sessions/?status=online")
      .then((result) => setSummary(result.summary))
      .catch((requestError) => setError(requestError.message));
  }, []);

  return (
    <section className="panel presence-summary flex flex-wrap items-center justify-between gap-4" aria-label="Employee presence">
      <span className="presence-orb"><Icon name="users" className="h-6 w-6" /></span>
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold">Employee presence</h3>
        {error ? (
          <p className="error-message mt-2" role="alert">{error}</p>
        ) : (
          <p className="mt-1 text-sm text-slate-600">
            {summary
              ? `${summary.online} online now · ${summary.checked_out_today} checked out today`
              : "Loading presence…"}
          </p>
        )}
      </div>
      <button className="button-secondary" type="button" onClick={onOpen}>View online users</button>
    </section>
  );
}

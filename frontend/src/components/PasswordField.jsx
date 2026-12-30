import { useState } from "react";

export default function PasswordField(props) {
  const [visible, setVisible] = useState(false);

  return (
    <div className="password-input-wrapper">
      <input {...props} type={visible ? "text" : "password"} className={`field-input password-input w-full ${props.className || ""}`} />
      <button
        className="password-visibility-toggle"
        type="button"
        aria-label={visible ? "Hide password" : "Show password"}
        aria-pressed={visible}
        onClick={() => setVisible((current) => !current)}
      >
        {visible ? "Hide" : "Show"}
      </button>
    </div>
  );
}

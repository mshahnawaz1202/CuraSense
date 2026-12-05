import { RefreshCw, Wand2 } from "lucide-react";

// A separate helper field, not a control inside the password input. It shows a
// strong random password and lets the clinician apply it to the new-password
// fields in one action.
export default function SuggestPassword({ value, onGenerate, onUse }) {
  return (
    <div className="field suggest-password">
      <span className="field-label">
        <span className="field-icon" aria-hidden="true">
          <Wand2 size={14} />
        </span>
        Suggest Password
      </span>
      <div className="suggest-password-row">
        <input
          className="input suggest-password-value"
          type="text"
          value={value}
          readOnly
          placeholder="Generate a strong random password"
          aria-label="Suggested strong password"
          spellCheck={false}
          autoComplete="off"
          onFocus={(event) => event.target.select()}
        />
        <button type="button" className="btn btn-secondary btn-sm" onClick={onGenerate}>
          <RefreshCw size={13} aria-hidden="true" />
          Generate
        </button>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={onUse}
          disabled={!value}
        >
          Use
        </button>
      </div>
      <span className="field-hint">
        A strong randomly generated password. Press Use to fill both password
        fields.
      </span>
    </div>
  );
}

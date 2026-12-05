import { useRef } from "react";

const LENGTH = 6;

export default function OtpInput({
  id = "otp",
  value = "",
  onChange,
  disabled = false,
  invalid = false,
}) {
  const refs = useRef([]);
  const digits = Array.from({ length: LENGTH }, (_, index) => value[index] ?? "");

  function focusBox(index) {
    const target = Math.min(Math.max(index, 0), LENGTH - 1);
    refs.current[target]?.focus();
    refs.current[target]?.select();
  }

  function commit(next) {
    onChange(next.replace(/\D/g, "").slice(0, LENGTH));
  }

  function handleChange(index, raw) {
    const typed = raw.replace(/\D/g, "");
    if (!typed) {
      commit(value.slice(0, index));
      focusBox(index);
      return;
    }
    // Multi-character input arrives from paste or an OTP autofill.
    const next = (
      value.slice(0, index) +
      typed +
      value.slice(index + typed.length)
    ).slice(0, LENGTH);
    commit(next);
    focusBox(next.length);
  }

  function handleKeyDown(index, event) {
    if (event.key === "Backspace") {
      event.preventDefault();
      commit(value.slice(0, index));
      focusBox(index - 1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      focusBox(index - 1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      focusBox(index + 1);
    }
  }

  function handlePaste(event) {
    event.preventDefault();
    const pasted = event.clipboardData.getData("text").replace(/\D/g, "");
    if (!pasted) return;
    const next = pasted.slice(0, LENGTH);
    commit(next);
    focusBox(next.length);
  }

  return (
    <div className="otp-input">
      {digits.map((digit, index) => (
        <input
          key={index}
          ref={(element) => {
            refs.current[index] = element;
          }}
          id={index === 0 ? id : `${id}-${index + 1}`}
          className="otp-box"
          type="text"
          inputMode="numeric"
          autoComplete={index === 0 ? "one-time-code" : "off"}
          maxLength={1}
          value={digit}
          aria-label={`Digit ${index + 1} of ${LENGTH}`}
          aria-invalid={invalid ? "true" : undefined}
          disabled={disabled}
          onChange={(event) => handleChange(index, event.target.value)}
          onKeyDown={(event) => handleKeyDown(index, event)}
          onPaste={handlePaste}
          onFocus={(event) => event.target.select()}
        />
      ))}
    </div>
  );
}

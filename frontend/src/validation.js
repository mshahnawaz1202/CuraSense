// Shared form validation. The API applies the same core rules; this layer keeps
// errors visible next to the field as the clinician types or leaves it.

export const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const FULL_NAME_PATTERN = /^[A-Za-z][A-Za-z .'-]*$/;

export function validateFullName(value, { label = "Full name" } = {}) {
  const text = String(value ?? "").trim();
  if (!text) return `${label} is required.`;
  if (!FULL_NAME_PATTERN.test(text)) {
    return `${label} must use English letters only.`;
  }
  return null;
}

export function validateEmail(value) {
  const text = String(value ?? "").trim();
  if (!text) return "Email is required.";
  if (!EMAIL_PATTERN.test(text)) return "Enter a valid email address.";
  return null;
}

export function validatePassword(value) {
  const text = String(value ?? "");
  if (!text) return "Password is required.";
  if (text.length < 8) return "Password must be at least 8 characters.";
  if (!/[A-Za-z]/.test(text) || !/[0-9]/.test(text)) {
    return "Password must include at least one letter and one number.";
  }
  // bcrypt hashes at most 72 bytes; the API rejects longer input outright.
  if (new TextEncoder().encode(text).length > 72) {
    return "Password must be at most 72 bytes.";
  }
  return null;
}

// Cryptographically random suggestion shown in the separate "Suggest Password"
// field on Signup and Reset Password. It always satisfies the shared policy.
export function generateStrongPassword(length = 16) {
  const lower = "abcdefghijkmnopqrstuvwxyz";
  const upper = "ABCDEFGHJKLMNPQRSTUVWXYZ";
  const digits = "23456789";
  const symbols = "!@#$%&*?-_";
  const all = lower + upper + digits + symbols;
  const size = Math.max(12, length);
  const randomIndex = (max) => {
    const buffer = new Uint32Array(1);
    crypto.getRandomValues(buffer);
    return buffer[0] % max;
  };
  const pick = (source) => source[randomIndex(source.length)];

  const characters = [
    pick(lower),
    pick(upper),
    pick(digits),
    pick(symbols),
  ];
  while (characters.length < size) characters.push(pick(all));

  // Fisher-Yates shuffle so the forced character classes are not predictable.
  for (let index = characters.length - 1; index > 0; index -= 1) {
    const swap = randomIndex(index + 1);
    [characters[index], characters[swap]] = [characters[swap], characters[index]];
  }
  return characters.join("");
}

export function passwordStrength(value) {
  const text = String(value ?? "");
  if (!text) {
    return { score: 0, label: "", checks: {} };
  }

  const checks = {
    length: text.length >= 8,
    long: text.length >= 12,
    mixedCase: /[a-z]/.test(text) && /[A-Z]/.test(text),
    numberAndSymbol: /[0-9]/.test(text) && /[^A-Za-z0-9]/.test(text),
  };

  const score = Object.values(checks).filter(Boolean).length;
  const labels = ["Very weak", "Weak", "Fair", "Good", "Strong"];
  return { score, label: labels[score] ?? "Strong", checks };
}

// Form validation rules and checker. Pure logic: no DOM access, so Node can import it.

// WHATWG "valid email address" pattern, as used by browsers for <input type="email">.
export const EMAIL_PATTERN =
  /^[a-zA-Z0-9.!#$%&'*+\/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/;

export const MIN_PASSWORD_LENGTH = 8;

export const MESSAGES = Object.freeze({
  required: "This field is required",
  email: "Enter a valid email address",
  min8: "Password must be at least 8 characters",
});

export const RULES = Object.freeze({
  register: {
    name: ["required"],
    email: ["required", "email"],
    password: ["required", "min8"],
    org_code: [],
  },
  org_register: {
    org_name: ["required"],
    admin_name: ["required"],
    email: ["required", "email"],
    password: ["required", "min8"],
  },
});

const CHECKS = {
  required: (v) => v.length > 0,
  email: (v) => EMAIL_PATTERN.test(v),
  min8: (v) => v.length >= MIN_PASSWORD_LENGTH,
};

function normalise(field, value) {
  const s = value === undefined || value === null ? "" : String(value);
  return field === "password" ? s : s.trim();
}

// Returns {field: message} for each failing field (first failing rule wins).
// An empty object means the form may be sent.
export function validate(values, rules) {
  const errors = {};
  const src = values || {};
  for (const [field, fieldRules] of Object.entries(rules)) {
    const value = normalise(field, src[field]);
    for (const rule of fieldRules) {
      if (!CHECKS[rule](value)) {
        errors[field] = MESSAGES[rule];
        break;
      }
    }
  }
  return errors;
}

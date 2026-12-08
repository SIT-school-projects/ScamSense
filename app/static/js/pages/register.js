// Register_Page: learner registration (Requirements 5.1–5.9).
import { api, errorText, waitText } from "../lib/api.js";
import { RULES } from "../lib/validate.js";
import { bindForm, setFormMessage } from "../ui/forms.js";
import { bindPasswordToggles } from "../ui/password.js";

bindPasswordToggles();

const form = document.getElementById("register-form");

if (form) {
  bindForm(form, {
    rules: RULES.register,
    submit: async (values) => {
      setFormMessage(form, "");
      const body = {
        name: values.name.trim(),
        email: values.email.trim(),
        password: values.password,
      };
      const orgCode = (values.org_code || "").trim();
      if (orgCode) body.org_code = orgCode;

      const { ok, status, data } = await api("POST", "/api/register", body);
      if (ok) {
        location.assign("/dashboard");
        return;
      }

      // Keep name, email and org code; clear the password.
      const password = form.elements.namedItem("password");
      if (password) password.value = "";
      setFormMessage(form, status === 429 ? waitText() : errorText(status, data));
    },
  });
}

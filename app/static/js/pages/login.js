// Login_Page: email + password login (Requirements 7.1–7.7).
import { api, errorText, waitText } from "../lib/api.js";
import { t } from "../lib/i18n.js";
import { loginDestination } from "../lib/nav.js";
import { bindForm, setFormMessage } from "../ui/forms.js";
import { bindPasswordToggles } from "../ui/password.js";

bindPasswordToggles();

const RULES = { email: ["required", "email"], password: ["required"] };

const form = document.getElementById("login-form");

if (form) {
  bindForm(form, {
    rules: RULES,
    submit: async (values) => {
      setFormMessage(form, "");
      // No onUnauthorized: a 401 here means wrong credentials, not an expired session.
      const { ok, status, data } = await api("POST", "/api/login", {
        email: values.email.trim(),
        password: values.password,
      });

      if (ok) {
        const next = new URLSearchParams(location.search).get("next");
        const me = await api("GET", "/api/me");
        const role = me.ok && me.data && me.data.user ? me.data.user.role : undefined;
        location.assign(loginDestination(next, role));
        return;
      }

      if (status === 400 || status === 401) {
        const password = form.elements.namedItem("password");
        if (password) password.value = "";
        setFormMessage(form, t("authpage.bad_credentials"));
        if (password) password.focus();
        return;
      }
      setFormMessage(form, status === 429 ? waitText() : errorText(status, data));
    },
  });
}

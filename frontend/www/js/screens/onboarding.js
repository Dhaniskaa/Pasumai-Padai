import { api, apiBase, isNative, setApiBase, token } from "../api.js";
import { getLang, setLang, t } from "../i18n.js";
import { $, busy, chips, errorState, formValues, html, input, mount } from "../ui.js";
import { profileSteps } from "./profile-form.js";

let step = "welcome";
let authMode = "register";

export async function render(ctx) {
  if (token.get() && ctx.state.profile && step === "welcome") step = profileSteps(ctx.state.profile)[0].key;
  const { view } = ctx;

  if (step === "welcome") {
    mount(view, html`<section class="welcome">
      <svg class="welcome__mark" aria-hidden="true"><use href="#i-logo"/></svg>
      <div class="stack"><h1>${t("welcome_title")}</h1><p class="lead">${t("welcome_sub")}</p></div>
      <form class="form" id="f" novalidate>
        ${chips("lang", [["ta", "தமிழ்"], ["en", "English"]], getLang(), { legend: t("choose_lang") })}
        ${isNative() || !apiBase() ? input("server", t("server"), { type: "url", value: apiBase() || "", hint: t("server_hint"), inputmode: "url", required: true }) : ""}
        <button class="btn btn--primary btn--block" type="submit">${t("get_started")}</button>
      </form></section>`);
    $("#f").addEventListener("change", (e) => { if (e.target.name === "lang") { setLang(e.target.value); window.dispatchEvent(new HashChangeEvent("hashchange")); } });
    $("#f").onsubmit = (e) => {
      e.preventDefault();
      const v = formValues(e.target);
      if (v.server !== undefined || (isNative() && !apiBase())) {
        if (!/^https?:\/\/[^\s]+$/.test(v.server || "")) { $("input[name=server]").setAttribute("aria-invalid", "true"); $("input[name=server]").focus(); return; }
        setApiBase(v.server);
      }
      step = "auth"; render(ctx);
    };
    return;
  }

  if (step === "auth") {
    mount(view, html`<section class="stack-lg">
      <div class="screen-head"><h1>${authMode === "register" ? t("register") : t("login")}</h1></div>
      <form class="form" id="f" novalidate>
        ${input("phone", t("phone"), { type: "tel", inputmode: "numeric", autocomplete: "tel", required: true })}
        ${input("password", t("password"), { type: "password", autocomplete: authMode === "register" ? "new-password" : "current-password", required: true })}
        <div id="err"></div>
        <button class="btn btn--primary btn--block" type="submit">${authMode === "register" ? t("register") : t("login")}</button>
        <button class="linkish" type="button" id="swap">${authMode === "register" ? t("have_account") : t("new_account")}</button>
      </form></section>`);
    $("#swap").onclick = () => { authMode = authMode === "register" ? "login" : "register"; render(ctx); };
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      const v = formValues(e.target);
      const phone = (v.phone || "").replace(/[\s-]/g, "");
      if (!/^\+?\d{10,13}$/.test(phone)) { $("input[name=phone]").setAttribute("aria-invalid", "true"); $("input[name=phone]").focus(); return; }
      if (!v.password || v.password.length < 6) { $("input[name=password]").setAttribute("aria-invalid", "true"); $("input[name=password]").focus(); return; }
      await busy(e.submitter, async () => {
        try {
          const res = await api(`/api/auth/${authMode}`, { method: "POST", body: { phone, password: v.password } });
          token.set(res.token);
          if (!res.onboarded) await api("/api/farmer/profile", { method: "PUT", body: { language: getLang() } });
          await ctx.refreshProfile();
          if (res.onboarded) return ctx.go("home");
          step = profileSteps(ctx.state.profile)[0].key;
          window.dispatchEvent(new HashChangeEvent("hashchange"));
        } catch (err) { mount($("#err"), errorState(err.message)); }
      });
    };
    return;
  }

  const steps = profileSteps(ctx.state.profile);
  const i = Math.max(0, steps.findIndex((s) => s.key === step));
  const s = steps[i];
  const last = i === steps.length - 1;
  mount(view, html`<section class="stack-lg">
    <div class="steps" aria-label="${i + 1} / ${steps.length}">${steps.map((_, j) => html`<span class="${j <= i ? "is-done" : ""}"></span>`)}</div>
    <div class="screen-head"><h1>${t(s.title)}</h1></div>
    <form class="form" id="f" novalidate>
      ${s.fields(ctx.state.profile)}
      <div id="err"></div>
      <div class="actions actions--row">
        <button class="btn" type="button" id="skip">${t("skip")}</button>
        <button class="btn btn--primary" type="submit">${last ? t("finish") : t("next")}</button>
      </div>
    </form></section>`);
  s.wire?.(view, ctx);

  const advance = async () => {
    if (last) {
      await api("/api/farmer/profile", { method: "PUT", body: { name: ctx.state.profile.name ?? "" } });
      await ctx.refreshProfile();
      step = "welcome";
      return ctx.go("home");
    }
    step = steps[i + 1].key;
    render(ctx);
  };
  $("#skip").onclick = () => advance().catch((err) => mount($("#err"), errorState(err.message)));
  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    await busy(e.submitter, async () => {
      try {
        await api("/api/farmer/profile", { method: "PUT", body: s.read(e.target) });
        await ctx.refreshProfile();
        await advance();
      } catch (err) { mount($("#err"), errorState(err.message)); }
    });
  };
}

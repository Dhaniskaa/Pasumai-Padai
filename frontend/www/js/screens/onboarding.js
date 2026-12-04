import { api, apiBase, isNative, setApiBase, token } from "../api.js";
import { getLang, setLang, t } from "../i18n.js";
import { $, busy, chips, errorState, formValues, html, icon, input, mount, toast } from "../ui.js";
import { profileSteps } from "./profile-form.js";

let step = "welcome";
let authMode = "register";
let otpPhone = "";
let verificationToken = "";
let demoOtp = "";
let draftPassword = "";

const pwRules = (pw = "") => ({
  len: pw.length >= 8,
  upper: /[A-Z]/.test(pw),
  lower: /[a-z]/.test(pw),
  num: /[0-9]/.test(pw),
  sym: /[^A-Za-z0-9\s]/.test(pw),
});
const pwStrong = (pw) => Object.values(pwRules(pw)).every(Boolean);

export async function render(ctx) {
  if (!token.get() && step !== "welcome" && step !== "auth") step = "welcome";
  if (token.get() && ctx.state.profile && step === "welcome") step = profileSteps(ctx.state.profile)[0].key;
  const { view } = ctx;

  if (step === "welcome") {
    ctx.state.onboardingBack = null;
    ctx.renderShell?.();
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
    ctx.state.onboardingBack = () => { step = "welcome"; render(ctx); };
    ctx.renderShell?.();
    const isReg = authMode === "register";
    mount(view, html`<section class="stack-lg">
      <div class="screen-head"><h1>${isReg ? t("register") : t("login")}</h1></div>
      <form class="form" id="f" novalidate>
        <div class="${isReg ? "otp-row" : ""}">
          ${input("phone", t("phone"), { type: "tel", value: otpPhone, inputmode: "numeric", autocomplete: "tel", required: true })}
          ${isReg ? html`<button type="button" class="btn" id="send-otp">${demoOtp ? t("otp_resend") : t("otp_send")}</button>` : ""}
        </div>
        ${isReg ? html`
          <div id="otp-box" ${demoOtp || verificationToken ? "" : "hidden"}>
            ${demoOtp && !verificationToken ? html`<p class="notice notice--ok">${t("otp_demo")}: <strong class="num">${demoOtp}</strong></p>` : ""}
            ${verificationToken ? html`<p class="notice notice--ok">${t("otp_verified")}</p>` : html`
              <div class="otp-row">
                ${input("otp", t("otp_code"), { type: "text", inputmode: "numeric", autocomplete: "one-time-code", placeholder: "0000" })}
                <button type="button" class="btn btn--primary" id="verify-otp">${t("otp_verify")}</button>
              </div>`}
          </div>` : ""}
        <div class="field">
          <label for="pw-input">${isReg ? t("pw_label_register") : t("pw_label_login")}</label>
          <div class="input-wrap">
            <input class="input" id="pw-input" name="password" type="password" value="${draftPassword}" autocomplete="${isReg ? "new-password" : "current-password"}" required>
            <button type="button" class="input-eye" id="pw-toggle" aria-label="${t("pw_show")}" aria-pressed="false">${icon("eye")}</button>
          </div>
          ${isReg ? html`<ul class="pw-rules" id="pw-rules">
            <li data-rule="len">○ ${t("pw_len")}</li>
            <li data-rule="upper">○ ${t("pw_upper")}</li>
            <li data-rule="lower">○ ${t("pw_lower")}</li>
            <li data-rule="num">○ ${t("pw_num")}</li>
            <li data-rule="sym">○ ${t("pw_sym")}</li>
          </ul>` : ""}
        </div>
        <div id="err"></div>
        <button class="btn btn--primary btn--block" type="submit">${isReg ? t("register") : t("login")}</button>
        <button class="linkish" type="button" id="swap">${isReg ? t("have_account") : t("new_account")}</button>
      </form></section>`);

    const phoneEl = $("input[name=phone]");
    const pwEl = $("#pw-input");
    const pwToggle = $("#pw-toggle");
    pwToggle.onclick = () => {
      const show = pwEl.type === "password";
      pwEl.type = show ? "text" : "password";
      pwToggle.setAttribute("aria-pressed", String(show));
      pwToggle.setAttribute("aria-label", t(show ? "pw_hide" : "pw_show"));
      mount(pwToggle, icon(show ? "eye-off" : "eye"));
    };

    if (isReg) {
      const updatePwRules = () => {
        draftPassword = pwEl.value;
        const res = pwRules(pwEl.value);
        for (const [k, ok] of Object.entries(res)) {
          const li = $(`#pw-rules [data-rule="${k}"]`);
          if (!li) continue;
          li.classList.toggle("is-ok", ok);
          li.textContent = `${ok ? "✓" : "○"} ${t("pw_" + k)}`;
        }
      };
      updatePwRules();
      pwEl.addEventListener("input", updatePwRules);
      phoneEl.addEventListener("input", () => {
        const cur = phoneEl.value.replace(/[\s-]/g, "");
        if (cur !== otpPhone) {
          verificationToken = "";
          demoOtp = "";
          const box = $("#otp-box");
          if (box) box.hidden = true;
          $("#send-otp").textContent = t("otp_send");
        }
      });

      $("#send-otp").onclick = async (e) => {
        const phone = phoneEl.value.replace(/[\s-]/g, "");
        if (!/^\+?\d{10,13}$/.test(phone)) { phoneEl.setAttribute("aria-invalid", "true"); phoneEl.focus(); return; }
        phoneEl.removeAttribute("aria-invalid");
        await busy(e.currentTarget, async () => {
          try {
            const res = await api("/api/auth/otp/send", { method: "POST", body: { phone } });
            otpPhone = phone;
            verificationToken = "";
            demoOtp = res.demo_otp || "";
            render(ctx);
            toast(`${t("otp_demo")}: ${demoOtp}`);
          } catch (err) { mount($("#err"), errorState(err.message)); }
        });
      };

      const verifyBtn = $("#verify-otp");
      if (verifyBtn) verifyBtn.onclick = async (e) => {
        const phone = phoneEl.value.replace(/[\s-]/g, "");
        const otp = ($("input[name=otp]")?.value || "").trim();
        if (!/^\d{4}$/.test(otp)) { toast(t("otp_enter")); $("input[name=otp]")?.focus(); return; }
        await busy(e.currentTarget, async () => {
          try {
            const res = await api("/api/auth/otp/verify", { method: "POST", body: { phone, otp } });
            verificationToken = res.verification_token;
            demoOtp = "";
            render(ctx);
            toast(t("otp_verified"));
          } catch (err) { mount($("#err"), errorState(err.message)); }
        });
      };
    }

    $("#swap").onclick = () => {
      authMode = isReg ? "login" : "register";
      verificationToken = "";
      demoOtp = "";
      draftPassword = "";
      render(ctx);
    };
    $("#f").onsubmit = async (e) => {
      e.preventDefault();
      const v = formValues(e.target);
      const phone = (v.phone || "").replace(/[\s-]/g, "");
      if (!/^\+?\d{10,13}$/.test(phone)) { phoneEl.setAttribute("aria-invalid", "true"); phoneEl.focus(); return; }
      phoneEl.removeAttribute("aria-invalid");
      if (isReg) {
        if (!verificationToken || phone !== otpPhone) {
          mount($("#err"), errorState(t("otp_need")));
          return;
        }
        if (!pwStrong(v.password || "")) {
          pwEl.setAttribute("aria-invalid", "true");
          pwEl.focus();
          mount($("#err"), errorState(t("pw_weak")));
          return;
        }
      } else if (!v.password || v.password.length < 6) {
        pwEl.setAttribute("aria-invalid", "true"); pwEl.focus(); return;
      }
      pwEl.removeAttribute("aria-invalid");
      await busy(e.submitter, async () => {
        try {
          const body = isReg ? { phone, password: v.password, verification_token: verificationToken } : { phone, password: v.password };
          const res = await api(`/api/auth/${authMode}`, { method: "POST", body });
          otpPhone = ""; verificationToken = ""; demoOtp = ""; draftPassword = "";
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
  ctx.state.onboardingBack = i > 0
    ? () => { step = steps[i - 1].key; render(ctx); }
    : () => { token.set(null); ctx.state.profile = null; step = "auth"; render(ctx); };
  ctx.renderShell?.();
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
      ctx.state.onboardingBack = null;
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

import { api, prefs } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, errorState, fmtNum, fmtRange, formValues, html, icon, input, mount, select, toast } from "../ui.js";

const SEASONS = ["kuruvai", "samba", "thaladi", "navarai", "kharif", "rabi", "summer"];
const SEASON_TA = { kuruvai: "குறுவை", samba: "சம்பா", thaladi: "தாளடி", navarai: "நவரை", kharif: "காரிஃப்", rabi: "ராபி", summer: "கோடை" };

export async function render({ view, state, lang, go }) {
  const p = state.profile;
  mount(view, html`
    <section class="screen-head"><h1>${t("crop_title")}</h1><p>${t("crop_sub")}</p></section>
    <a class="link-row card" href="#/disease"><span class="link-row__icon">${icon("leaf")}</span><span class="link-row__text"><strong>${t("t_disease")}</strong><small>${t("t_disease_d")}</small></span>${icon("chevron")}</a>
    <form class="form" id="f" novalidate>
      <div class="stack"><span class="field__label">${t("npk_title")}</span><small class="hint">${t("soil_skip_hint")}</small>
        <div class="grid-3">
          ${input("nitrogen", "N", { type: "number", value: p.nitrogen, min: 0, max: 500, inputmode: "decimal" })}
          ${input("phosphorus", "P", { type: "number", value: p.phosphorus, min: 0, max: 500, inputmode: "decimal" })}
          ${input("potassium", "K", { type: "number", value: p.potassium, min: 0, max: 500, inputmode: "decimal" })}
        </div></div>
      ${input("ph", t("ph"), { type: "number", value: p.ph, min: 0, max: 14, step: 0.1, inputmode: "decimal" })}
      <div class="grid-2">
        ${input("temperature", t("temp"), { type: "number", min: -10, max: 55, step: 0.1, inputmode: "decimal" })}
        ${input("humidity", t("hum"), { type: "number", min: 0, max: 100, inputmode: "decimal" })}
      </div>
      <button type="button" class="btn btn--small" id="fill-wx">${t("use_weather")}</button>
      ${input("rainfall", t("rainfall"), { type: "number", min: 0, max: 5000, inputmode: "decimal", hint: t("rainfall_hint"), required: true })}
      ${select("season", t("season"), [["", "–"], ...SEASONS.map((s) => [s, lang === "ta" ? SEASON_TA[s] : s[0].toUpperCase() + s.slice(1)])], "")}
      <button class="btn btn--primary btn--block" type="submit">${t("recommend")}</button>
    </form>
    <section id="out" aria-live="polite"></section>`);

  $("#fill-wx").onclick = async () => {
    try {
      const w = await api("/api/weather/current");
      $("input[name=temperature]").value = w.current.temperature;
      $("input[name=humidity]").value = w.current.humidity;
      toast(w.source);
    } catch (e) { toast(e.message); }
  };

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    const v = formValues(e.target);
    const rain = $("input[name=rainfall]");
    if (v.rainfall == null) { rain.setAttribute("aria-invalid", "true"); rain.focus(); return; }
    rain.removeAttribute("aria-invalid");
    await busy(e.submitter, async () => {
      try {
        const r = await api("/api/crops/recommend", { method: "POST", body: { ...v, language: lang } });
        showResult(r, p, go);
      } catch (err) {
        mount($("#out"), err.status === 503 ? html`<div class="state"><h2>${t("model_missing")}</h2><p>${err.message}</p></div>` : errorState(err.message));
      }
      $("#out").scrollIntoView({ block: "start" });
    });
  };
}

const suitBadge = (s) => html`<span class="badge ${s === "suited" ? "badge--ok" : s === "limited" ? "badge--warn" : "badge--bad"}">${t("suit_" + s)}</span>`;

function cropCard(c, p) {
  return html`<article class="card">
    <div class="result-head"><h3>${c.name}</h3>${suitBadge(c.suitability)}</div>
    <div class="stack"><div class="row row--between"><span class="meta">${t("confidence")}</span><span class="num">${fmtNum(c.model_confidence * 100)}%</span></div>
      <div class="meter" aria-hidden="true"><span style="--v:${c.model_confidence}"></span></div></div>
    <dl class="facts">
      <dt>${t("duration")}</dt><dd class="num">${c.duration_days[0]}–${c.duration_days[1]} ${t("days")}</dd>
      <dt>${t("water_need")}</dt><dd class="num">${c.water_mm ? `${c.water_mm[0]}–${c.water_mm[1]} mm` : "–"}</dd>
      <dt>${t("season")}</dt><dd>${c.seasons}</dd>
      ${c.budget ? html`
        <dt>${t("budget_calc")} (${c.budget.area_acres} ac)</dt><dd class="num"><strong>₹${fmtNum(c.budget.total_inr)}</strong></dd>
        <dt>${t("budget_range")}</dt><dd class="num">${fmtRange(c.budget.range_inr)}</dd>`
      : html`<dt>${t("est_cost")}${p.area_acres ? ` (${p.area_acres} ac)` : " (1 ac)"}</dt><dd class="num">${fmtRange(c.estimated_cost_inr)}</dd>`}
    </dl>
    ${c.budget ? html`<details class="more"><summary>${t("budget_breakdown")} · ₹${fmtNum(c.budget.per_acre_inr)}/ac</summary><div>
      <dl class="facts">${Object.entries(c.budget.breakdown_inr).map(([k, v]) => html`<dt>${t("b_" + k)}</dt><dd class="num">₹${fmtNum(v)}</dd>`)}</dl>
      <p class="meta">${t("budget_auto")}</p></div></details>` : ""}
    ${c.soil_fit === false || c.water_risk ? html`<div class="row">${c.soil_fit === false ? html`<span class="badge badge--warn">${t("soil_fit_no")}</span>` : ""}${c.water_risk ? html`<span class="badge badge--warn">${t("water_risk")}</span>` : ""}</div>` : ""}
    ${c.reasons.length ? html`<ul class="bullets meta">${c.reasons.map((r) => html`<li>${r}</li>`)}</ul>` : ""}
    <details class="more"><summary>${t("risks")}</summary><div><ul class="bullets">${c.risks.map((r) => html`<li>${r}</li>`)}</ul></div></details>
    <button type="button" class="btn btn--small" data-plan="${c.crop}">${icon("calendar")}${t("use_crop")}</button>
  </article>`;
}

function showResult(r, p, go) {
  const out = $("#out");
  mount(out, html`<div class="stack-lg">
    ${r.note ? html`<p class="notice notice--warn">${r.note}</p>` : ""}
    <h2 class="section">${t("recommended")}</h2>
    ${r.recommended.map((c) => cropCard(c, p))}
    ${r.alternatives.length ? html`<h2 class="section">${t("alternatives")}</h2>${r.alternatives.map((c) => cropCard(c, p))}` : ""}
    <p class="label-src">${r.disclaimer} Model: ${r.model_version}</p>
  </div>`);
  out.querySelectorAll("[data-plan]").forEach((b) => (b.onclick = () => { prefs.set("agrimate.planCrop", b.dataset.plan); go("plan"); }));
}

import { api, prefs } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, errorState, fmtNum, fmtRange, formValues, html, icon, input, mount, select, toast } from "../ui.js";
import { SOILS } from "./profile-form.js";

const SEASONS = ["kuruvai", "samba", "thaladi", "navarai", "kharif", "rabi", "summer"];
const SEASON_TA = { kuruvai: "குறுவை", samba: "சம்பா", thaladi: "தாளடி", navarai: "நவரை", kharif: "காரிஃப்", rabi: "ராபி", summer: "கோடை" };
const SOIL_FIELDS = [["nitrogen", "nitrogen"], ["phosphorus", "phosphorus"], ["potassium", "potassium"], ["ph", "ph"]];

export async function render({ view, state, lang, go }) {
  const p = state.profile;
  let soilSource = p.nitrogen != null ? "test" : null; // "ai" once the soil model fills the fields
  mount(view, html`
    <section class="screen-head"><h1>${t("crop_title")}</h1><p>${t("crop_sub")}</p></section>
    <a class="link-row card" href="#/disease"><span class="link-row__icon">${icon("leaf")}</span><span class="link-row__text"><strong>${t("t_disease")}</strong><small>${t("t_disease_d")}</small></span>${icon("chevron")}</a>
    <form class="form" id="f" novalidate>
      ${select("soil_type", t("soil_type"), [["", t("unknown")], ...SOILS.map((s) => [s, t(s)])], p.soil_type ?? "")}
      <div class="stack"><span class="field__label">${t("npk_title")}</span><small class="hint" id="soil-hint">${t("soil_skip_hint")}</small>
        <div class="grid-3">
          ${input("nitrogen", "N", { type: "number", value: p.nitrogen, min: 0, max: 500, inputmode: "decimal" })}
          ${input("phosphorus", "P", { type: "number", value: p.phosphorus, min: 0, max: 500, inputmode: "decimal" })}
          ${input("potassium", "K", { type: "number", value: p.potassium, min: 0, max: 500, inputmode: "decimal" })}
        </div></div>
      ${input("ph", t("ph"), { type: "number", value: p.ph, min: 0, max: 14, step: 0.1, inputmode: "decimal" })}
      <button type="button" class="btn btn--small" id="fill-soil">${icon("leaf")}${t("soil_ai_fill")}</button>
      <div class="grid-2">
        ${input("temperature", t("temp"), { type: "number", min: -10, max: 55, step: 0.1, inputmode: "decimal" })}
        ${input("humidity", t("hum"), { type: "number", min: 0, max: 100, inputmode: "decimal" })}
      </div>
      <button type="button" class="btn btn--small" id="fill-wx">${t("use_weather")}</button>
      <small class="meta" id="wx-note" aria-live="polite"></small>
      ${input("rainfall", t("rainfall"), { type: "number", min: 0, max: 5000, inputmode: "decimal", hint: t("rainfall_hint"), required: true })}
      ${select("season", t("season"), [["", "–"], ...SEASONS.map((s) => [s, lang === "ta" ? SEASON_TA[s] : s[0].toUpperCase() + s.slice(1)])], "")}
      <button class="btn btn--primary btn--block" type="submit">${t("recommend")}</button>
    </form>
    <section id="out" aria-live="polite"></section>`);

  const field = (n) => $(`[name=${n}]`);
  const fillSoil = async (quiet) => {
    try {
      const soil = field("soil_type").value;
      const e = await api(`/api/crops/soil-estimate${soil ? `?soil_type=${encodeURIComponent(soil)}` : ""}`);
      SOIL_FIELDS.forEach(([n, k]) => (field(n).value = e[k]));
      soilSource = "ai";
      const err = e.typical_error;
      $("#soil-hint").textContent = `${t("soil_ai_note")} ${e.based_on.state}${soil ? ` · ${t(soil)}` : ""} · ${t("typical_error")}: ±${err.nitrogen} N, ±${err.phosphorus} P, ±${err.potassium} K, ±${err.ph} pH`;
    } catch (err) { if (!quiet) toast(err.message); }
  };
  const fillWeather = async (quiet) => {
    try {
      const w = await api("/api/weather/current");
      field("temperature").value = w.current.temperature;
      field("humidity").value = w.current.humidity;
      $("#wx-note").textContent = w.source;  // shown under the button, so nothing covers the Recommend button
    } catch (e) { if (!quiet) toast(e.message); }
  };

  const note = (n, text) => (field(n).closest(".field").querySelector("small").textContent = text);
  const fillConditions = async () => {
    try {
      const c = await api("/api/crops/conditions");
      if (c.season?.season && !field("season").value) {
        field("season").value = c.season.season;
        note("season", `${t("season_auto")} ${c.season.state || ""}`.trim());
      }
      if (c.rainfall && !field("rainfall").value) {
        field("rainfall").value = Math.round(c.rainfall.rainfall_mm);
        note("rainfall", `${t("rain_auto")} ${c.rainfall.years} ${t("years")} (${fmtNum(c.rainfall.min_mm)}–${fmtNum(c.rainfall.max_mm)} mm) · ${c.rainfall.source}`);
      } else if (c.rainfall_error) note("rainfall", `${c.rainfall_error} ${t("rainfall_hint")}`);
    } catch { /* farmer can still type the values */ }
  };

  $("#fill-soil").onclick = () => fillSoil(false);
  $("#fill-wx").onclick = () => fillWeather(false);
  field("soil_type").onchange = () => { if (soilSource !== "test") fillSoil(false); };
  SOIL_FIELDS.forEach(([n]) => field(n).addEventListener("input", () => (soilSource = "test")));
  // Autofill like the weather: soil values from the AI when the farmer has no soil test, weather from today's forecast.
  if (soilSource !== "test") fillSoil(true);
  fillWeather(true);
  fillConditions();

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    const v = formValues(e.target);
    const rain = field("rainfall");
    if (v.rainfall == null) { rain.setAttribute("aria-invalid", "true"); rain.focus(); return; }
    rain.removeAttribute("aria-invalid");
    await busy(e.submitter, async () => {
      try {
        const body = { ...v, soil_type: v.soil_type || null, soil_source: soilSource, language: lang };
        const r = await api("/api/crops/recommend", { method: "POST", body });
        showResult(r, p, go);
      } catch (err) {
        mount($("#out"), err.status === 503 ? html`<div class="state"><h2>${t("model_missing")}</h2><p>${err.message}</p></div>` : errorState(err.message));
      }
      $("#out").scrollIntoView({ block: "start" });
    });
  };
}

const suitBadge = (s) => html`<span class="badge ${s === "suited" ? "badge--ok" : s === "limited" ? "badge--warn" : "badge--bad"}">${t("suit_" + s)}</span>`;
const dayLabel = (d) => `${t("day")} ${d}`;
const link = (url) => html`<a href="${url}" target="_blank" rel="noopener">${t("official_site")}</a>`;

function loanBlock(loan) {
  if (!loan) return "";
  return html`<details class="more"><summary>${t("loan_title")} · ₹${fmtNum(loan.amount_inr)}</summary><div class="stack">
    <dl class="facts"><dt>${t("loan_amount")}</dt><dd class="num">₹${fmtNum(loan.amount_inr)}</dd>
      <dt>${t("loan_repay")}</dt><dd class="num">${loan.months} ${t("months")}</dd></dl>
    ${loan.options.map((o) => html`<div class="stack"><strong>${o.name}</strong>
      <dl class="facts">
        <dt>${t("interest_prompt")} (${o.prompt_rate_pct}%)</dt><dd class="num">₹${fmtNum(o.interest_if_prompt_inr)}</dd>
        <dt>${t("interest_late")} (${o.rate_pct}%)</dt><dd class="num">₹${fmtNum(o.interest_if_late_inr)}</dd>
      </dl>
      ${o.above_subsidised_limit ? html`<p class="meta">${t("subsidy_limit_note")}</p>` : ""}
      ${o.collateral_may_be_needed ? html`<p class="meta">${t("collateral_note")}</p>` : ""}
      <p class="meta"><strong>${t("how_apply")}:</strong> ${o.apply} ${link(o.official_source)}</p></div>`)}
    <p class="label-src">${loan.note}</p></div></details>`;
}

function profitBlock(pr) {
  if (!pr) return "";
  const pc = pr.price;
  return html`<div class="stack profit">
    <dl class="facts">
      <dt>${t("yield_expected")} (${pr.area_acres} ac)</dt><dd class="num">${fmtNum(pr.yield_kg[0])}–${fmtNum(pr.yield_kg[1])} kg<br><small class="meta">${pr.yield_quintal[0]}–${pr.yield_quintal[1]} ${t("quintal")}</small></dd>
      ${pc ? html`
        <dt>${t("mandi_price")}</dt><dd class="num">₹${fmtNum(pc.modal_inr_per_quintal)}/${t("quintal")}<br><small class="meta">₹${pc.per_kg_inr}/kg</small></dd>
        <dt>${t("farm_price")}</dt><dd class="num">₹${pr.farmer_price_per_kg}/kg<br><small class="meta">${pr.farmer_share_pct}% ${t("farm_share")} · ${pr.loss_pct}% ${t("farm_loss")}</small></dd>
        <dt>${t("income_expected")}</dt><dd class="num">${fmtRange(pr.income_inr)}</dd>
        <dt>${t("profit_expected")}</dt><dd class="num"><strong class="${pr.profit_mid_inr < 0 ? "neg" : "pos"}">${fmtRange(pr.profit_inr)}</strong></dd>` : ""}
    </dl>
    ${pc ? html`<p class="label-src">${t("price_from")} ${pc.example_market} · ${t("price_level_" + pc.level)} (${pc.markets} ${t("markets")}) · ${pc.date} · ${pc.source}</p>`
      : html`<p class="meta">${t("price_unavailable")}</p>`}
    ${pc ? html`<p class="label-src">${pr.price_basis}</p>` : ""}
  </div>`;
}

function cropCard(c, p, i) {
  const plan = c.plan;
  return html`<article class="card">
    <div class="result-head"><h3>${i + 1}. ${c.name}</h3>${suitBadge(c.suitability)}</div>
    <div class="stack"><div class="row row--between"><span class="meta">${t("confidence")}</span><span class="num">${fmtNum(c.model_confidence * 100)}%</span></div>
      <div class="meter" aria-hidden="true"><span style="--v:${c.model_confidence}"></span></div></div>
    <dl class="facts">
      ${c.budget ? html`
        <dt>${t("budget_calc")} (${c.budget.area_acres} ac)</dt><dd class="num"><strong>₹${fmtNum(c.budget.total_inr)}</strong></dd>
        <dt>${t("budget_range")}</dt><dd class="num">${fmtRange(c.budget.range_inr)}</dd>`
      : html`<dt>${t("est_cost")}${p.area_acres ? ` (${p.area_acres} ac)` : " (1 ac)"}</dt><dd class="num">${fmtRange(c.estimated_cost_inr)}</dd>`}
      <dt>${t("duration")}</dt><dd class="num">${c.duration_days[0]}–${c.duration_days[1]} ${t("days")}</dd>
      <dt>${t("water_need")}</dt><dd class="num">${c.water_mm ? `${c.water_mm[0]}–${c.water_mm[1]} mm` : "–"}</dd>
      <dt>${t("season")}</dt><dd>${c.seasons}</dd>
    </dl>
    ${profitBlock(c.profit)}
    ${c.soil_fit === false || c.water_risk ? html`<div class="row">${c.soil_fit === false ? html`<span class="badge badge--warn">${t("soil_fit_no")}</span>` : ""}${c.water_risk ? html`<span class="badge badge--warn">${t("water_risk")}</span>` : ""}</div>` : ""}
    ${c.reasons.length ? html`<ul class="bullets meta">${c.reasons.map((r) => html`<li>${r}</li>`)}</ul>` : ""}
    ${c.budget ? html`<details class="more"><summary>${t("budget_breakdown")} · ₹${fmtNum(c.budget.per_acre_inr)}/ac</summary><div>
      <dl class="facts">${Object.entries(c.budget.breakdown_inr).map(([k, v]) => html`<dt>${t("b_" + k)}</dt><dd class="num">₹${fmtNum(v)}</dd>`)}</dl>
      <p class="meta">${t("budget_auto")}</p></div></details>` : ""}
    ${plan ? html`
      <details class="more"><summary>${t("steps_title")} (${plan.steps.length})</summary><div>
        <ol class="bullets">${plan.steps.map((s) => html`<li><strong class="num">${dayLabel(s.day)}</strong> · ${s.title}<br><small class="meta">${s.detail}</small></li>`)}</ol></div></details>
      ${plan.schemes.length ? html`<details class="more"><summary>${t("schemes_title")} (${plan.schemes.length})</summary><div class="stack">
        ${plan.schemes.map((s) => html`<div class="stack"><strong>${s.name}</strong><span class="meta">${s.why}</span>
          <small>${s.benefits}</small><small class="meta"><strong>${t("how_apply")}:</strong> ${s.apply} ${link(s.official_source)}</small></div>`)}
      </div></details>` : ""}
      ${loanBlock(plan.loan)}` : ""}
    <details class="more"><summary>${t("risks")}</summary><div><ul class="bullets">${c.risks.map((r) => html`<li>${r}</li>`)}</ul></div></details>
    <button type="button" class="btn btn--small" data-plan="${c.crop}">${icon("calendar")}${t("use_crop")}</button>
  </article>`;
}

function showResult(r, p, go) {
  const out = $("#out");
  mount(out, html`<div class="stack-lg">
    ${r.note ? html`<p class="notice notice--warn">${r.note}</p>` : ""}
    <h2 class="section">${t("recommended")} (${r.recommended.length})</h2>
    ${r.recommended.map((c, i) => cropCard(c, p, i))}
    ${r.alternatives.length ? html`<details class="more"><summary>${t("alternatives")} (${r.alternatives.length})</summary><div>${r.alternatives.map((c) => html`
      <div class="row row--between"><span>${c.name}</span><span class="num">${c.budget ? `₹${fmtNum(c.budget.total_inr)}` : fmtRange(c.estimated_cost_inr)}${c.profit?.profit_inr ? html`<br><small class="meta">${t("profit_expected")}: ${fmtRange(c.profit.profit_inr)}</small>` : ""}</span></div>`)}</div></details>` : ""}
    <p class="label-src">${r.disclaimer} Model: ${r.model_version}</p>
  </div>`);
  out.querySelectorAll("[data-plan]").forEach((b) => (b.onclick = () => { prefs.set("agrimate.planCrop", b.dataset.plan); go("plan"); }));
}

import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, chips, errorState, fmtDate, fmtNum, formValues, html, input, loading, mount, select } from "../ui.js";

export async function render({ view, state, lang }) {
  const p = state.profile;
  mount(view, html`<section class="screen-head"><h1>${t("irr_title")}</h1><p>${t("irr_sub")}</p></section><div id="body">${loading()}</div>`);
  let crops;
  try { crops = (await api(`/api/crops?lang=${lang}`)).filter((c) => c.suitability !== "not_suited"); }
  catch (e) { return mount($("#body"), errorState(e.message)); }
  if (p.latitude == null) return mount($("#body"), html`<div class="state"><p>${t("no_location")}</p><a class="btn" href="#/profile">${t("set_location")}</a></div>`);

  mount($("#body"), html`<form class="form" id="f" novalidate>
      ${select("crop", t("crop"), crops.map((c) => [c.key, c.name]), p.current_crop || "rice")}
      ${chips("stage", ["initial", "development", "mid", "late"].map((s) => [s, t("st_" + s)]), null, { legend: t("stage") })}
      ${input("days_after_sowing", t("das"), { type: "number", min: 0, max: 400, inputmode: "numeric", hint: t("optional") })}
      ${chips("soil_moisture", [["dry", t("dry")], ["moist", t("moist")], ["wet", t("wet")]], null, { legend: t("soil_obs") })}
      ${chips("irrigation_method", ["flood", "furrow", "sprinkler", "drip"].map((m) => [m, t(m)]), p.irrigation_method, { legend: t("method") })}
      <button class="btn btn--primary btn--block" type="submit">${t("get_advice")}</button>
    </form><section id="out" aria-live="polite"></section>`);

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    const v = formValues(e.target);
    await busy(e.submitter, async () => {
      try { show(await api("/api/irrigation/advice", { method: "POST", body: { ...v, language: lang } })); }
      catch (err) { mount($("#out"), errorState(err.message)); }
      $("#out").scrollIntoView({ block: "start" });
    });
  };
}

function show(r) {
  const cls = r.decision === "irrigate_now" ? "notice--warn" : "notice--ok";
  mount($("#out"), html`<article class="card">
    <p class="notice ${cls}"><strong>${r.message}</strong></p>
    ${r.litres_per_acre_3days != null ? html`<div class="stack"><span class="meta">${t("litres_acre")}</span><span class="big-figure num">${fmtNum(r.litres_per_acre_3days)}</span>
      <span class="meta num">${fmtNum(r.water_need_mm_3days, 1)} mm${r.litres_total_3days ? `, ${fmtNum(r.litres_total_3days)} L total` : ""}</span></div>` : ""}
    <dl class="facts"><dt>${t("stage")}</dt><dd>${t("st_" + r.stage)}</dd><dt>${t("next_check")}</dt><dd class="num">${fmtDate(r.next_assessment)}</dd></dl>
    ${r.tips.length ? html`<ul class="bullets">${r.tips.map((x) => html`<li>${x}</li>`)}</ul>` : ""}
    <details class="more"><summary>${t("how_calc")}</summary><div><ul class="bullets num">${r.calculation.map((x) => html`<li>${x}</li>`)}</ul></div></details>
    <p class="label-src">${r.label} ${r.weather_source}</p>
  </article>`);
}

import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, chips, emptyState, errorState, fmtDate, fmtNum, fmtRange, formValues, html, icon, input, loading, mount, select } from "../ui.js";

const GRAINS = { en: { paddy: "Paddy", rice: "Milled rice", maize: "Maize", wheat: "Wheat", millet: "Millets", pulses: "Pulses", groundnut: "Groundnut" },
                 ta: { paddy: "நெல்", rice: "அரிசி", maize: "மக்காச்சோளம்", wheat: "கோதுமை", millet: "சிறுதானியம்", pulses: "பருப்பு", groundnut: "நிலக்கடலை" } };

export async function render({ view, state, lang }) {
  const p = state.profile;
  mount(view, html`
    <section class="screen-head"><h1>${t("sto_title")}</h1><p>${t("sto_sub")}</p></section>
    <form class="form" id="f" novalidate>
      ${select("grain", t("grain"), Object.entries(GRAINS[lang]), "paddy")}
      <div class="grid-2">
        ${input("quantity_kg", t("qty"), { type: "number", min: 1, inputmode: "numeric", required: true })}
        ${input("harvest_date", t("harvest_date"), { type: "date" })}
      </div>
      ${chips("storage_space", [["indoor_room", t("indoor_room")], ["open_yard", t("open_yard")], ["none", t("none_space")]], "indoor_room", { legend: t("space") })}
      ${chips("existing_facilities", ["platform", "tarpaulin", "hermetic", "bins", "warehouse_access"].map((k) => [k, t(k)]), [], { type: "checkbox", legend: t("have") })}
      ${input("moisture_pct", t("moisture"), { type: "number", min: 0, max: 60, step: 0.1, inputmode: "decimal", hint: t("moisture_hint") })}
      <button class="btn btn--primary btn--block" type="submit">${t("check_risk")}</button>
    </form>
    <section id="out" aria-live="polite"></section>
    <a class="link-row card" href="#/transport"><span class="link-row__icon">${icon("truck")}</span><span class="link-row__text"><strong>${t("move_harvest")}</strong><small>${t("t_transport_d")}</small></span>${icon("chevron")}</a>
    <section class="stack" aria-labelledby="near-h"><h2 class="section" id="near-h">${t("nearby_storage")}</h2><div id="near">${loading()}</div></section>`);

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    const v = formValues(e.target);
    const q = $("input[name=quantity_kg]");
    if (!v.quantity_kg) { q.setAttribute("aria-invalid", "true"); q.focus(); return; }
    q.removeAttribute("aria-invalid");
    await busy(e.submitter, async () => {
      try { show(await api("/api/storage/analyze", { method: "POST", body: { ...v, language: lang } })); }
      catch (err) { mount($("#out"), errorState(err.message)); }
      $("#out").scrollIntoView({ block: "start" });
    });
  };
  nearby();
}

function show(r) {
  const cls = { low: "badge--ok", medium: "badge--warn", high: "badge--bad" }[r.risk_level];
  mount($("#out"), html`<div class="stack-lg">
    <article class="card">
      <div class="result-head"><h3>${t("risk")}</h3><span class="badge ${cls}">${t("risk_" + r.risk_level)}</span></div>
      ${r.warnings.map((w) => html`<p class="notice notice--warn">${w}</p>`)}
      <details class="more"><summary>${t("why_risk")}</summary><div><ul class="bullets">${r.factors.map((f) => html`<li>${f}</li>`)}</ul>
        ${r.weather_source ? html`<p class="label-src">${r.weather_source}</p>` : ""}</div></details>
    </article>
    <section class="stack"><h2 class="section">${t("methods")}</h2>
      <div class="table-wrap"><table class="plain"><thead><tr><th>${t("methods")}</th><th>${t("est_cost")}</th></tr></thead><tbody>
        ${r.options.map((o) => html`<tr><td><strong>${o.name}</strong>${o.priority === "suggested" ? html` <span class="badge badge--ok">${t("suggest_tag")}</span>` : ""}<br><span class="meta">${o.why}</span></td>
          <td class="num">${o.estimated_cost_inr ? fmtRange(o.estimated_cost_inr) : "–"}${o.within_budget === false ? html`<br><span class="badge badge--warn">${t("budget_over")}</span>` : ""}</td></tr>`)}
      </tbody></table></div>
      <p class="label-src">${r.cost_note} (${fmtNum(r.bags_50kg)} × 50 kg)</p>
    </section>
    <section class="card"><h2 class="section">${t("checklist")}</h2>
      <ul class="list">${r.checklist.map((c) => html`<li><label class="check"><input type="checkbox"><span class="check__text"><strong>${c}</strong></span></label></li>`)}</ul></section>
    <section class="stack"><h2 class="section">${t("reminders")}</h2>
      <ul class="list">${r.reminders.map((m) => html`<li class="list-row"><span>${m.text}</span><span class="num meta">${fmtDate(m.date)}</span></li>`)}</ul></section>
    <p class="label-src">${r.disclaimer}</p>
  </div>`);
}

async function nearby() {
  try {
    const r = await api("/api/storage/nearby");
    const maps = (f) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent([f.name, f.address, f.district, "Tamil Nadu"].filter(Boolean).join(", "))}`;
    mount($("#near"), r.items.length
      ? html`<div class="stack">
        <p class="meta">${r.beyond_radius ? t("store_beyond") : `${t("store_within")} ${fmtNum(r.radius_km)} km`} · ${fmtNum(r.active_records)} ${t("store_registered")}</p>
        <ul class="list">${r.items.map((f) => html`<li class="list-item stack">
          <div class="row row--between"><strong>${f.name}</strong><span class="num"><strong>≈ ${fmtNum(f.distance_km, 1)} km</strong></span></div>
          ${f.operator && f.operator !== f.name ? html`<span class="meta">${f.operator}</span>` : ""}
          <span class="meta">${[f.address, f.district].filter(Boolean).join(", ").replace(/(\s*,)+/g, ",")}</span>
          <div class="row">${f.capacity_tonnes ? html`<span class="badge badge--ok">${fmtNum(f.capacity_tonnes)} ${t("tonnes")}</span>` : ""}
            ${f.valid_until ? html`<span class="badge">${t("store_valid")} ${fmtDate(f.valid_until, true)}</span>` : ""}
            ${f.location_precision === "district" ? html`<span class="badge badge--warn">${t("store_district_loc")}</span>` : ""}</div>
          <div class="row">${f.contact ? html`<a class="btn btn--small" href="tel:${f.contact}">${t("call")} ${f.contact}</a>` : ""}
            <a class="btn btn--small" href="${maps(f)}" target="_blank" rel="noopener">${icon("pin")}${t("directions")}</a></div>
          ${f.registration_id ? html`<span class="label-src">WDRA ID ${f.registration_id}</span>` : ""}</li>`)}</ul>
        <p class="label-src">${r.items[0].source}. ${r.location_note || ""}</p></div>`
      : emptyState(t("nearby_storage"), r.note || "–"));
  } catch (e) { mount($("#near"), errorState(e.message)); }
}

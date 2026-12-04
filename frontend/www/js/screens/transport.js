import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, errorState, fmtNum, fmtRange, formValues, html, icon, input, mount, toast } from "../ui.js";

export async function render({ view, state, lang }) {
  const p = state.profile;
  mount(view, html`
    <section class="screen-head"><h1>${t("tr_title")}</h1><p>${t("tr_sub")}</p></section>
    ${p.latitude == null ? html`<div class="state"><p>${t("no_location")}</p><a class="btn" href="#/profile">${t("set_location")}</a></div>` : html`
    <form class="form" id="f" novalidate>
      ${input("produce", t("produce"), { value: p.current_crop || "", required: true })}
      <div class="grid-2">
        ${input("quantity_kg", t("qty"), { type: "number", min: 1, inputmode: "numeric", required: true })}
        ${input("delivery_date", t("delivery"), { type: "date" })}
      </div>
      ${input("destination", t("destination"), { required: true, placeholder: "Oddanchatram" })}
      <label class="check"><input type="checkbox" name="has_own_vehicle"><span class="check__text"><strong>${t("own_vehicle")}</strong></span></label>
      <button class="btn btn--primary btn--block" type="submit">${t("estimate")}</button>
    </form>
    <section id="out" aria-live="polite"></section>
    <section class="stack" id="mk-section" hidden><h2 class="section">${t("nearby_markets")}</h2><div id="mk"></div></section>`}`);
  if (p.latitude == null) return;

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    const v = formValues(e.target);
    for (const k of ["produce", "quantity_kg", "destination"]) {
      const el = $(`input[name=${k}]`);
      if (!v[k]) { el.setAttribute("aria-invalid", "true"); el.focus(); return; }
      el.removeAttribute("aria-invalid");
    }
    await busy(e.submitter, async () => {
      try { show(await api("/api/transport/estimate", { method: "POST", body: { ...v, language: lang } })); }
      catch (err) { mount($("#out"), errorState(err.message)); }
      $("#out").scrollIntoView({ block: "start" });
    });
  };
  markets();
}

function show(r) {
  mount($("#out"), html`<div class="stack-lg">
    <article class="card">
      <div class="result-head"><h3>${r.destination}</h3><span class="big-figure num">${fmtNum(r.distance_km)} km</span></div>
      <p class="label-src">${t("distance")}: ${r.distance_note}</p>
      <div class="table-wrap"><table class="plain"><thead><tr><th>${t("vehicle")}</th><th>${t("one_way")}</th><th>${t("with_return")}</th></tr></thead><tbody>
        ${r.options.filter((o) => o.suitable).map((o) => html`<tr><td><strong>${o.name}</strong>${o.key === r.suggested ? html`<br><span class="badge badge--ok">${t("suggested")}</span>` : ""}
          <br><span class="meta">${t("trips")}: ${o.trips}${o.load_pct ? `, ${o.load_pct}%` : ""}</span>${o.note ? html`<br><span class="meta">${o.note}</span>` : ""}</td>
          <td class="num">${fmtRange(o.cost_one_way_inr)}</td><td class="num">${fmtRange(o.cost_with_empty_return_inr)}${o.within_budget === false ? html`<br><span class="badge badge--warn">${t("budget_over")}</span>` : ""}</td></tr>`)}
      </tbody></table></div>
      <p class="label-src">${r.label}</p>
    </article>
    <section class="stack"><h2 class="section">${t("handling")}</h2><ul class="bullets">${r.handling.map((h) => html`<li>${h}</li>`)}</ul></section>
    <button type="button" class="btn btn--block" id="req">${icon("share")}${t("request")}</button>
    <div id="reqout"></div>
  </div>`);
  $("#req").onclick = (e) => busy(e.currentTarget, async () => {
    try {
      const s = await api(`/api/transport/requests/${r.request_id}/submit`, { method: "POST" });
      mount($("#reqout"), html`<div class="well"><p>${s.share_text}</p><p class="label-src">${s.note}</p>
        <button type="button" class="btn btn--primary" id="share">${icon("share")}${t("share")}</button></div>`);
      $("#share").onclick = async () => {
        try {
          if (navigator.share) await navigator.share({ text: s.share_text });
          else { await navigator.clipboard.writeText(s.share_text); toast("Copied"); }
        } catch { /* user cancelled */ }
      };
    } catch (err) { toast(err.message); }
  });
}

async function markets() {
  try {
    const r = await api("/api/markets/nearby");
    if (!r.items.length) {
      $("#mk-section").hidden = true;
      mount($("#mk"), "");
      return;
    }
    $("#mk-section").hidden = false;
    mount($("#mk"), html`<ul class="list">${r.items.map((m) => html`<li class="link-row"><span class="link-row__text"><strong>${m.name}</strong><small>${m.market_type || ""} ${fmtNum(m.distance_km, 1)} km</small><small class="label-src">${m.source}</small></span></li>`)}</ul>`);
  } catch {
    $("#mk-section").hidden = true;
    mount($("#mk"), "");
  }
}

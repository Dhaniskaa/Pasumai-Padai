// Today's mandi prices near the farmer (Agmarknet via data.gov.in) with the expected profit on their land.
import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, emptyState, errorState, fmtNum, fmtRange, html, loading, mount } from "../ui.js";

export async function render({ view, state, lang }) {
  const p = state.profile;
  mount(view, html`
    <section class="screen-head"><h1>${t("mk_title")}</h1><p>${t("mk_sub")}</p></section>
    <section id="out" aria-live="polite">${loading()}</section>`);
  let r;
  try {
    r = await api(`/api/crops/market?language=${lang}`, { timeout: 45000 });
  } catch (e) {
    return mount($("#out"), e.status === 503 ? emptyState(t("price_unavailable"), e.message) : errorState(e.message));
  }
  const place = [r.district, r.state].filter(Boolean).join(", ");
  const seasonal = r.items.filter((x) => !x.perennial), trees = r.items.filter((x) => x.perennial);
  const row = (x) => {
    const pc = x.price, pr = x.profit;
    return html`<article class="card">
      <div class="result-head"><h3>${x.name}</h3><span class="badge num">₹${fmtNum(pc.modal_inr_per_quintal)}/${t("quintal")}</span></div>
      <dl class="facts">
        <dt>${t("mandi_price")}</dt><dd class="num">₹${pc.per_kg_inr}/kg<br><small class="meta">₹${fmtNum(pc.min_inr_per_quintal)}–${fmtNum(pc.max_inr_per_quintal)}/${t("quintal")}</small></dd>
        ${pr ? html`
          <dt>${t("yield_expected")} (${pr.area_acres} ac)</dt><dd class="num">${pr.yield_quintal[0]}–${pr.yield_quintal[1]} ${t("quintal")}</dd>
          <dt>${t("farm_price")}</dt><dd class="num">₹${pr.farmer_price_per_kg}/kg<br><small class="meta">${pr.farmer_share_pct}% ${t("farm_share")} · ${pr.loss_pct}% ${t("farm_loss")}</small></dd>
          <dt>${t("income_expected")}</dt><dd class="num">${fmtRange(pr.income_inr)}</dd>
          <dt>${t("budget_calc")}</dt><dd class="num">₹${fmtNum(x.budget_inr)}</dd>
          <dt>${t("profit_expected")}</dt><dd class="num"><strong class="${pr.profit_mid_inr < 0 ? "neg" : "pos"}">${fmtRange(pr.profit_inr)}</strong></dd>` : ""}
      </dl>
      <p class="label-src">${t("price_from")} ${pc.example_market} · ${t("price_level_" + pc.level)} (${pc.markets} ${t("markets")}) · ${pc.date}</p>
    </article>`;
  };
  mount($("#out"), html`<div class="stack">
    ${r.from_saved_file ? html`<p class="notice notice--warn">${t(r.live_loading ? "mk_loading" : "mk_saved")} ${r.saved_at ? r.saved_at.slice(0, 10) : ""}</p>` : ""}
    <p class="meta">${t("mk_for")} ${place} · ${r.area_acres} ${t("acres")}</p>
    ${r.items.length ? "" : emptyState(t("price_unavailable"), "")}
    ${seasonal.map(row)}
    ${trees.length ? html`<h2 class="section">${t("mk_trees")}</h2><p class="meta">${t("mk_trees_note")}</p>${trees.map(row)}` : ""}
    ${r.not_reported_today.length ? html`<p class="meta">${t("mk_missing")}: ${r.not_reported_today.join(", ")}</p>` : ""}
    <p class="label-src">${r.note} · ${r.source}</p></div>`);
}

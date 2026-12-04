import { api } from "../api.js";
import { getLang, t } from "../i18n.js";
import { $, busy, emptyState, errorState, fmtDate, fmtNum, formValues, html, input, loading, mount, select, toast, todayISO } from "../ui.js";

const PERIODS = ["day", "month", "year"];
const money = (x) => (x < 0 ? `−₹${fmtNum(-x)}` : `₹${fmtNum(x)}`);
const signed = (x) => html`<strong class="num ${x < 0 ? "neg" : "pos"}">${money(x)}</strong>`;
const unit = (u) => t("u_" + (u || "unit"));
const unit1 = (u) => t("u1_" + (u || "unit")); // one unit, for prices

export async function render(ctx) {
  const { view } = ctx;
  mount(view, html`<section class="screen-head"><h1>${t("cat_title")}</h1><p>${t("cat_sub")}</p></section>
    <section id="list">${loading("skeleton--card")}</section>
    <details class="more" id="add-box"><summary>${t("add_cattle")}</summary><div id="add-wrap"></div></details>`);
  let types;
  try { types = (await api(`/api/livestock/types?lang=${getLang()}`)).types; } catch (e) { return mount($("#list"), errorState(e.message)); }
  const byKey = Object.fromEntries(types.map((k) => [k.key, k]));
  mount($("#add-wrap"), html`<form class="form" id="add" novalidate>
      <div class="grid-2">${select("cattle_type", t("cattle_type"), types.map((k) => [k.key, k.name]), "cow")}
        ${input("count", t("count"), { type: "number", value: 1, min: 1, inputmode: "numeric" })}</div>
      ${input("breed", t("breed_or_name"), { hint: t("optional") })}
      <div class="grid-2">${input("vet_name", t("vet"))}${input("vet_phone", t("vet_phone"), { type: "tel", inputmode: "tel" })}</div>
      <p class="meta">${t("lv_add_hint")}</p>
      <button class="btn btn--primary" type="submit">${t("save")}</button>
    </form>`);
  const countHint = () => {
    const k = byKey[$("#add [name=cattle_type]").value];
    $("#add [name=count]").closest(".field").querySelector("small").textContent = k?.count_hint || "";
  };
  $("#add [name=cattle_type]").onchange = countHint;
  $("#add").onsubmit = async (e) => {
    e.preventDefault();
    await busy(e.submitter, async () => {
      try { await api("/api/cattle", { method: "POST", body: formValues(e.target) }); await ctx.refreshProfile(); render(ctx); }
      catch (err) { toast(err.message); }
    });
  };
  load(ctx, byKey);
}

function summaryCard(s) {
  return html`<article class="card">
    <h2 class="section">${t("lv_summary")}</h2>
    <dl class="facts">
      <dt>${t("lv_income")}</dt><dd class="num">${money(s.income_month_inr)}</dd>
      <dt>${t("lv_cost")}</dt><dd class="num">${money(s.cost_month_inr)}</dd>
      <dt>${t("lv_profit")}</dt><dd>${signed(s.profit_month_inr)}</dd>
      <dt>${t("lv_profit_year")}</dt><dd>${signed(s.profit_year_inr)}</dd>
    </dl></article>`;
}

function manureCard(m) {
  if (!m) return "";
  const sus = m.sustainability;
  const n = m.nutrients_kg_year;
  return html`<article class="card">
    <div class="result-head"><h2 class="section">${t("mn_title")}</h2>
      <span class="badge ${sus.level === "high" ? "badge--ok" : sus.level === "medium" ? "badge--warn" : "badge--bad"}">${t("sus_" + sus.level)}</span></div>
    <div class="stack"><div class="row row--between"><span class="meta">${t("sus_score")}</span><span class="num"><strong>${sus.score}</strong>/100</span></div>
      <div class="meter" aria-hidden="true"><span style="--v:${sus.score / 100}"></span></div></div>
    <dl class="facts">
      <dt>${t("mn_fresh")}</dt><dd class="num">${fmtNum(m.fresh_manure_kg_day)} kg/${t("per_day")}</dd>
      <dt>${t("mn_compost")}</dt><dd class="num">${fmtNum(m.compost_tonnes_year, 1)} t</dd>
      <dt>${t("mn_npk")}</dt><dd class="num">${n.n} – ${n.p2o5} – ${n.k2o} kg</dd>
      <dt>${t("mn_value")}</dt><dd class="num">${money(m.fertiliser_value_inr_year)}/${t("per_year")}</dd>
      <dt>${t("mn_covers")}</dt><dd class="num">${fmtNum(m.acres_covered, 1)} ${t("mn_of")} ${fmtNum(m.farm_acres, 1)} ${t("acres_word")} (${m.coverage_pct}%)</dd>
      <dt>${t("mn_yield")}</dt><dd class="num">+${m.yield_benefit_pct[0]}–${m.yield_benefit_pct[1]}%</dd>
    </dl>
    <p class="${m.biogas.possible ? "notice notice--ok" : "meta"}">${m.biogas.possible
      ? `${t("mn_biogas_yes")} ${fmtNum(m.biogas.gas_m3_day, 1)} m³/${t("per_day")} · ${fmtNum(m.biogas.lpg_kg_month, 1)} kg LPG · ${money(m.biogas.saving_inr_month)}/${t("per_month")}`
      : t("mn_biogas_no")}</p>
    <details class="more"><summary>${t("sus_parts")}</summary><div><dl class="facts">
      ${Object.entries(sus.parts).map(([k, v]) => html`<dt>${t("sp_" + k)}</dt><dd class="num">${v}/${{ manure_coverage: 40, fertiliser_replaced: 30 }[k] ?? 10}</dd>`)}
    </dl></div></details>
    <details class="more" open><summary>${t("lv_uses")}</summary><div>
      <ul class="bullets">${m.advice.map((a) => html`<li>${a}</li>`)}</ul>
      <ul class="bullets meta">${m.tips.map((a) => html`<li>${a}</li>`)}</ul></div></details>
    <p class="label-src">${m.note}</p></article>`;
}

function econBlock(c, k) {
  const e = c.economics;
  if (!e.product) return html`<p class="meta">${t("lv_no_product")}</p>
    <dl class="facts"><dt>${t("lv_cost")}</dt><dd class="num">${money(e.cost_month_inr)}</dd></dl>`;
  const src = e.price_source === "mandi" && e.mandi
    ? `${t("src_mandi")}: ${e.mandi.example_market}, ${e.mandi.date}` : t("src_" + e.price_source);
  return html`<dl class="facts">
      <dt>${t("p_" + e.product)}</dt><dd class="num">${fmtNum(e.output_per_animal, 2)} ${unit(e.unit)} / ${t("lv_each")} / ${t("per_" + e.period)}</dd>
      <dt>${t("lv_total_out")}</dt><dd class="num">${fmtNum(e.output_per_month, 1)} ${unit(e.unit)}</dd>
      <dt>${t("lv_price")}</dt><dd class="num">₹${fmtNum(e.price_inr, 2)} / ${unit1(e.unit)}<br><small class="meta">${src}</small></dd>
      <dt>${t("lv_income")}</dt><dd class="num">${money(e.income_month_inr)}</dd>
      <dt>${t("lv_cost")}</dt><dd class="num">${money(e.cost_month_inr)}</dd>
      <dt>${t("lv_profit")}</dt><dd>${signed(e.profit_month_inr)}</dd>
    </dl>
    ${e.uses_defaults ? html`<p class="meta">${t("lv_defaults_used")}</p>` : ""}`;
}

function editForm(c, k) {
  const e = c.economics;
  const products = k?.products || [];
  return html`<details class="more"><summary>${t("lv_edit")}</summary><div><form class="form" data-form="edit">
    ${input("count", k?.count_hint || t("count"), { type: "number", value: c.count, min: 1, inputmode: "numeric" })}
    ${products.length > 1 ? select("product", t("lv_product"), products.map((p) => [p.key, t("p_" + p.key)]), e.product) : ""}
    ${products.length ? html`<div class="grid-2">
      ${input("output_qty", `${t("lv_output")} (${unit(e.unit)})`, { type: "number", value: e.output_per_animal, min: 0, step: "any", inputmode: "decimal" })}
      ${select("output_period", t("lv_period"), PERIODS.map((p) => [p, t("per_" + p)]), e.period)}</div>
      ${input("sale_price_inr", `${t("lv_price")} (₹ / ${unit1(e.unit)})`, { type: "number", value: e.price_inr, min: 0, step: "any", inputmode: "decimal" })}` : ""}
    ${input("cost_month_inr", t("lv_cost_each"), { type: "number", value: e.cost_per_animal_month_inr, min: 0, step: "any", inputmode: "decimal" })}
    ${input("breed", t("breed_or_name"), { value: c.breed, hint: t("optional") })}
    <div class="row"><button class="btn btn--primary" type="submit">${t("save")}</button>
      <button class="btn" type="button" data-reset>${t("lv_reset")}</button></div>
  </form></div></details>`;
}

async function load(ctx, byKey) {
  const box = $("#list");
  let r;
  try { r = await api(`/api/cattle?lang=${getLang()}`); } catch (e) { return mount(box, errorState(e.message)); }
  if (!r.items.length) { mount(box, emptyState(t("no_cattle"), r.note)); $("#add-box").open = true; return; }
  const today = todayISO();
  mount(box, html`<div class="stack-lg">
    ${summaryCard(r.summary)}
    ${manureCard(r.summary.manure)}
    ${r.items.map((c) => {
      const k = byKey[c.cattle_type];
      return html`<article class="card" data-id="${c.id}" data-kind="${c.cattle_type}">
      <div class="result-head"><h3>${k?.name || c.cattle_type}${c.breed ? `, ${c.breed}` : ""}</h3><span class="big-figure num">${fmtNum(c.count)}</span></div>
      ${econBlock(c, k)}
      ${editForm(c, k)}
      ${c.vet_phone ? html`<a class="btn btn--small" href="tel:${c.vet_phone}">${t("call_vet")}${c.vet_name ? `: ${c.vet_name}` : ""}</a>` : ""}
      <details class="more"><summary>${t("reminders")} (${c.reminders.filter((m) => !m.done).length})</summary><div class="stack">
      ${c.reminders.length ? html`<ul class="list">${c.reminders.map((m) => html`<li><label class="check"><input type="checkbox" data-rem="${m.id}" ${m.done ? html`checked` : ""}>
        <span class="check__text"><strong>${m.title}</strong><small class="meta num">${t(m.kind)}, ${fmtDate(m.due_date)}</small>
        ${!m.done && m.due_date < today ? html`<small class="badge badge--warn">${t("overdue")}</small>` : ""}</span></label></li>`)}</ul>` : ""}
      <form class="form" data-form="rem">
        <div class="grid-2">${select("kind", t("kind"), ["feeding", "vaccination", "other"].map((x) => [x, t(x)]), "vaccination")}${input("due_date", t("due"), { type: "date", value: today })}</div>
        ${input("title", t("title"))}<button class="btn" type="submit">${t("add_reminder")}</button></form></div></details>
      ${c.economics.product === "milk" ? html`<details class="more"><summary>${t("last_days")}</summary><div class="stack">
        ${c.milk.length ? html`<table class="plain"><tbody>${c.milk.map((m) => html`<tr><td>${fmtDate(m.day)}</td><td class="num">${fmtNum(m.litres, 1)} L</td></tr>`)}</tbody></table>` : html`<p class="meta">–</p>`}
        <form class="composer" data-form="milk"><input class="input" name="litres" type="number" min="0" max="500" step="0.1" inputmode="decimal" aria-label="${t("litres")}" placeholder="${t("litres")}">
          <button class="btn" type="submit">${t("add_milk")}</button></form></div></details>` : ""}
      <button type="button" class="linkish" data-del>${t("remove")}</button>
    </article>`;
    })}
    <p class="label-src">${r.defaults_note} ${r.note}</p></div>`);

  box.querySelectorAll("article[data-id]").forEach((card) => {
    const id = card.dataset.id;
    const reload = () => load(ctx, byKey);
    card.querySelectorAll("[data-rem]").forEach((b) => (b.onchange = () => api(`/api/cattle/${id}/reminders/${b.dataset.rem}/done`, { method: "POST" }).catch((e) => toast(e.message))));
    const edit = card.querySelector("[data-form=edit]");
    edit.onsubmit = async (e) => {
      e.preventDefault();
      const v = formValues(edit);
      if (!(v.count >= 1)) return edit.count.focus();
      await busy(e.submitter, async () => {
        try { await api(`/api/cattle/${id}`, { method: "PATCH", body: { breed: null, ...v } }); toast(t("saved")); reload(); } catch (err) { toast(err.message); }
      });
    };
    edit.querySelector("[data-reset]").onclick = async () => {
      try {
        await api(`/api/cattle/${id}`, { method: "PATCH", body: { product: null, output_qty: null, output_period: null, sale_price_inr: null, cost_month_inr: null } });
        reload();
      } catch (err) { toast(err.message); }
    };
    // Changing the product shows that product's typical amount and price, so the farmer starts from sensible numbers.
    const prod = edit.querySelector("[name=product]");
    if (prod) prod.onchange = () => {
      const d = byKey[card.dataset.kind]?.products.find((p) => p.key === prod.value);
      if (!d) return;
      edit.output_qty.value = d.per_animal; edit.output_period.value = d.period; edit.sale_price_inr.value = d.price_inr;
    };
    card.querySelector("[data-form=rem]").onsubmit = async (e) => {
      e.preventDefault();
      const v = formValues(e.target);
      if (!v.title) return e.target.title.focus();
      try { await api(`/api/cattle/${id}/reminders`, { method: "POST", body: v }); reload(); } catch (err) { toast(err.message); }
    };
    const milk = card.querySelector("[data-form=milk]");
    if (milk) milk.onsubmit = async (e) => {
      e.preventDefault();
      const litres = Number(e.target.litres.value);
      if (!e.target.litres.value || litres < 0) return e.target.litres.focus();
      try { await api(`/api/cattle/${id}/milk`, { method: "POST", body: { day: today, litres } }); reload(); } catch (err) { toast(err.message); }
    };
    card.querySelector("[data-del]").onclick = async () => {
      if (!confirm(`${t("remove")}?`)) return;
      try { await api(`/api/cattle/${id}`, { method: "DELETE" }); reload(); } catch (err) { toast(err.message); }
    };
  });
}

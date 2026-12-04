import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, emptyState, errorState, fmtDate, fmtNum, formValues, html, input, loading, mount, select, toast, todayISO } from "../ui.js";

const TYPES = ["cow", "buffalo", "goat", "bullock", "sheep", "other"];

export async function render(ctx) {
  const { view } = ctx;
  mount(view, html`<section class="screen-head"><h1>${t("cat_title")}</h1><p>${t("cat_sub")}</p></section><section id="list">${loading("skeleton--card")}</section>
    <details class="more" id="add-box"><summary>${t("add_cattle")}</summary><div>
      <form class="form" id="add" novalidate>
        <div class="grid-2">${select("cattle_type", t("cattle_type"), TYPES.map((k) => [k, t(k)]), "cow")}
          ${input("count", t("count"), { type: "number", value: 1, min: 1, inputmode: "numeric" })}</div>
        ${input("breed", t("breed"), { hint: t("optional") })}
        <div class="grid-2">${input("vet_name", t("vet"))}${input("vet_phone", t("vet_phone"), { type: "tel", inputmode: "tel" })}</div>
        <button class="btn btn--primary" type="submit">${t("save")}</button>
      </form></div></details>`);
  $("#add").onsubmit = async (e) => {
    e.preventDefault();
    await busy(e.submitter, async () => {
      try { await api("/api/cattle", { method: "POST", body: formValues(e.target) }); await ctx.refreshProfile(); render(ctx); }
      catch (err) { toast(err.message); }
    });
  };
  load(ctx);
}

async function load(ctx) {
  const box = $("#list");
  let r;
  try { r = await api("/api/cattle"); } catch (e) { return mount(box, errorState(e.message)); }
  if (!r.items.length) { mount(box, emptyState(t("no_cattle"), r.note)); $("#add-box").open = true; return; }
  const today = todayISO();
  mount(box, html`<div class="stack-lg">${r.items.map((c) => html`<article class="card" data-id="${c.id}">
      <div class="result-head"><h3>${t(c.cattle_type)}${c.breed ? `, ${c.breed}` : ""}</h3><span class="big-figure num">${c.count}</span></div>
      ${c.vet_phone ? html`<a class="btn btn--small" href="tel:${c.vet_phone}">${t("call_vet")}${c.vet_name ? `: ${c.vet_name}` : ""}</a>` : ""}
      <h4 class="field__label">${t("reminders")}</h4>
      ${c.reminders.length ? html`<ul class="list">${c.reminders.map((m) => html`<li><label class="check"><input type="checkbox" data-rem="${m.id}" ${m.done ? html`checked` : ""}>
        <span class="check__text"><strong>${m.title}</strong><small class="meta num">${t(m.kind)}, ${fmtDate(m.due_date)}</small>
        ${!m.done && m.due_date < today ? html`<small class="badge badge--warn">${t("overdue")}</small>` : ""}</span></label></li>`)}</ul>` : ""}
      <details class="more"><summary>${t("add_reminder")}</summary><div><form class="form" data-form="rem">
        <div class="grid-2">${select("kind", t("kind"), ["feeding", "vaccination", "other"].map((k) => [k, t(k)]), "vaccination")}${input("due_date", t("due"), { type: "date", value: today })}</div>
        ${input("title", t("title"))}<button class="btn" type="submit">${t("save")}</button></form></div></details>
      <h4 class="field__label">${t("last_days")}</h4>
      ${c.milk.length ? html`<table class="plain"><tbody>${c.milk.map((m) => html`<tr><td>${fmtDate(m.day)}</td><td class="num">${fmtNum(m.litres, 1)} L</td></tr>`)}</tbody></table>` : html`<p class="meta">–</p>`}
      <form class="composer" data-form="milk"><input class="input" name="litres" type="number" min="0" max="500" step="0.1" inputmode="decimal" aria-label="${t("litres")}" placeholder="${t("litres")}">
        <button class="btn" type="submit">${t("add_milk")}</button></form>
      <button type="button" class="linkish" data-del>${t("remove")}</button>
    </article>`)}<p class="label-src">${r.note}</p></div>`);

  box.querySelectorAll("article[data-id]").forEach((card) => {
    const id = card.dataset.id;
    card.querySelectorAll("[data-rem]").forEach((b) => (b.onchange = () => api(`/api/cattle/${id}/reminders/${b.dataset.rem}/done`, { method: "POST" }).catch((e) => toast(e.message))));
    card.querySelector("[data-form=rem]").onsubmit = async (e) => {
      e.preventDefault();
      const v = formValues(e.target);
      if (!v.title) return e.target.title.focus();
      try { await api(`/api/cattle/${id}/reminders`, { method: "POST", body: v }); load(ctx); } catch (err) { toast(err.message); }
    };
    card.querySelector("[data-form=milk]").onsubmit = async (e) => {
      e.preventDefault();
      const litres = Number(e.target.litres.value);
      if (!e.target.litres.value || litres < 0) return e.target.litres.focus();
      try { await api(`/api/cattle/${id}/milk`, { method: "POST", body: { day: today, litres } }); load(ctx); } catch (err) { toast(err.message); }
    };
    card.querySelector("[data-del]").onclick = async () => {
      if (!confirm(`${t("remove")}?`)) return;
      try { await api(`/api/cattle/${id}`, { method: "DELETE" }); load(ctx); } catch (err) { toast(err.message); }
    };
  });
}

import { api, prefs } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, emptyState, errorState, fmtDate, formValues, html, input, loading, mount, select, todayISO } from "../ui.js";
import { taskRow, wireTasks } from "./home.js";

export async function render(ctx) {
  const { view, lang } = ctx;
  mount(view, html`<section class="screen-head"><h1>${t("plan_title")}</h1><p>${t("plan_sub")}</p></section><div id="body">${loading()}</div>`);
  try {
    const s = await api(`/api/schedule?lang=${lang}`);
    const wanted = prefs.get("agrimate.planCrop");
    if (!s.schedule || wanted) return creator(ctx, wanted);
    const groups = (list) => html`<ul class="list">${list.map((x) => html`${taskRow(x)}`)}</ul>`;
    mount($("#body"), html`<div class="stack-lg">
      <article class="card">
        <div class="result-head"><h3>${s.schedule.crop_name}</h3><span class="meta num">${t("day_n")} ${s.schedule.day}</span></div>
        <div class="meter" role="img" aria-label="${t("progress")} ${Math.round(s.schedule.progress * 100)}%"><span style="--v:${s.schedule.progress}"></span></div>
        <p class="meta num">${t("progress")}: ${s.schedule.done}/${s.schedule.total}</p>
      </article>
      ${s.overdue.length ? html`<section class="stack"><h2 class="section">${t("overdue")}</h2>${groups(s.overdue)}</section>` : ""}
      <section class="stack"><h2 class="section">${t("today_field")}</h2>${s.today.length ? groups(s.today) : html`<p>${t("no_tasks_today")}</p>`}</section>
      <section class="stack"><h2 class="section">${t("upcoming")}</h2>
        <ul class="list">${s.upcoming.map((x) => html`<li class="check"><span class="num meta">${fmtDate(x.due_date)}</span><span class="check__text"><strong>${x.title}</strong>${x.weather_warning ? html`<small class="badge badge--warn">${x.weather_warning}</small>` : ""}</span></li>`)}</ul></section>
      <details class="more"><summary>${t("all_tasks")}</summary><div>${groups(s.all)}</div></details>
      <button type="button" class="linkish" id="new">${t("start_plan")}</button>
      <p class="label-src">${s.note}</p>
    </div>`);
    wireTasks($("#body"));
    $("#new").onclick = () => creator(ctx, null);
  } catch (e) { mount($("#body"), errorState(e.message)); }
}

async function creator(ctx, wanted) {
  const { lang, state } = ctx;
  const crops = await api(`/api/crops?lang=${lang}`);
  const today = todayISO();
  mount($("#body"), html`${wanted ? "" : emptyState(t("no_plan"), t("no_plan_d"))}
    <form class="form" id="f" novalidate>
      ${select("crop", t("crop"), crops.map((c) => [c.key, c.name]), wanted || state.profile.current_crop || "rice")}
      ${input("sowing_date", t("sowing_date"), { type: "date", value: today, required: true })}
      <button class="btn btn--primary btn--block" type="submit">${t("create_plan")}</button>
    </form>`);
  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    await busy(e.submitter, async () => {
      try {
        await api("/api/schedule", { method: "POST", body: formValues(e.target) });
        prefs.set("agrimate.planCrop", null);
        await ctx.refreshProfile();
        render(ctx);
      } catch (err) { mount($("#body"), errorState(err.message)); }
    });
  };
}

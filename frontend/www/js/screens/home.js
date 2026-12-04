import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, emptyState, errorState, fmtNum, html, icon, loading, mount, toast } from "../ui.js";

export const taskRow = (task) => html`<li>
  <label class="check"><input type="checkbox" data-task="${task.id}" ${task.completed ? html`checked` : ""}>
    <span class="check__text"><strong>${task.title}</strong>${task.detail ? html`<small class="meta">${task.detail}</small>` : ""}
    ${task.weather_warning ? html`<small class="badge badge--warn">${task.weather_warning}</small>` : ""}</span></label></li>`;

export function wireTasks(root) {
  root.querySelectorAll("input[data-task]").forEach((box) => (box.onchange = async () => {
    try { await api("/api/schedule/tasks/complete", { method: "POST", body: { task_id: Number(box.dataset.task), completed: box.checked } }); }
    catch (e) { box.checked = !box.checked; toast(e.message); }
  }));
}

export async function render({ view, state, lang }) {
  const p = state.profile;
  const today = new Date().toLocaleDateString(lang === "ta" ? "ta-IN" : "en-IN", { weekday: "long", day: "numeric", month: "long" });
  mount(view, html`
    <section class="hello stack"><p class="meta">${today}</p><h1>${t("hello")}${p.name ? `, ${p.name}` : ""}</h1></section>
    <section class="card" id="wx" aria-label="${t("weather")}">${loading()}</section>
    <section class="stack" aria-labelledby="ledger-h">
      <div class="ledger__head"><h2 class="section" id="ledger-h">${t("today_field")}</h2><a class="meta" href="#/plan">${t("open_plan")}</a></div>
      <div id="ledger">${loading()}</div>
    </section>
    <section class="stack" aria-labelledby="tools-h">
      <h2 class="section" id="tools-h">${t("tools")}</h2>
      <ul class="list">
        ${[["market", "rupee"], ["disease", "leaf"], ["irrigation", "drop"], ["plan", "calendar"], ["transport", "truck"], ["schemes", "landmark"], ["sustainable", "recycle"],
           ...(p.has_cattle ? [["cattle", "cow"]] : [])].map(([r, ic]) => {
          const key = { market: "t_market", disease: "t_disease", irrigation: "t_irrigation", plan: "t_plan", transport: "t_transport", schemes: "t_schemes", sustainable: "t_sustain", cattle: "t_cattle" }[r];
          return html`<li><a class="link-row" href="#/${r}"><span class="link-row__icon">${icon(ic)}</span><span class="link-row__text"><strong>${t(key)}</strong><small>${t(key + "_d")}</small></span>${icon("chevron")}</a></li>`;
        })}
      </ul>
    </section>`);

  loadWeather(p, lang);
  loadLedger(lang);
}

async function loadWeather(p, lang) {
  const box = $("#wx");
  if (p.latitude == null) {
    return mount(box, html`<p>${t("no_location")}</p><a class="btn btn--small" href="#/profile">${icon("pin")}${t("set_location")}</a>`);
  }
  try {
    const w = await api("/api/weather/current");
    const c = w.current, d = w.today || {};
    mount(box, html`
      <div class="weather"><div class="weather__temp num">${fmtNum(c.temperature)}°</div>
        <div class="stats">
          <div class="stat"><span class="stat__label">${t("humidity")}</span><span class="stat__value">${fmtNum(c.humidity)}%</span></div>
          <div class="stat"><span class="stat__label">${t("rain_chance")}</span><span class="stat__value">${fmtNum(d.rain_prob)}%</span></div>
          <div class="stat"><span class="stat__label">${t("wind")}</span><span class="stat__value">${fmtNum(c.wind_speed)} km/h</span></div>
        </div></div>
      ${w.alerts.map((a) => html`<p class="notice notice--warn">${a[lang] || a.en}</p>`)}
      <p class="label-src">${w.source}</p>`);
  } catch (e) { mount(box, html`<p class="meta">${t("weather_err")}</p><p class="label-src">${e.message}</p>`); }
}

async function loadLedger(lang) {
  const box = $("#ledger");
  try {
    const s = await api(`/api/schedule?lang=${lang}`);
    if (!s.schedule) return mount(box, emptyState(t("no_plan"), t("no_plan_d"), html`<a class="btn btn--primary" href="#/plan">${t("start_plan")}</a>`));
    const items = [...s.overdue.slice(0, 3), ...s.today];
    mount(box, html`<div class="card">
      <div class="row row--between"><span class="ledger__day">${s.schedule.crop_name}, ${t("day_n")} ${s.schedule.day}</span><span class="meta num">${s.schedule.done}/${s.schedule.total}</span></div>
      <div class="meter" role="img" aria-label="${t("progress")} ${Math.round(s.schedule.progress * 100)}%"><span style="--v:${s.schedule.progress}"></span></div>
      ${items.length ? html`<ul class="list">${items.map(taskRow)}</ul>` : html`<p>${t("no_tasks_today")}</p>
        ${s.upcoming[0] ? html`<p class="meta">${t("upcoming")}: ${s.upcoming[0].title} (${s.upcoming[0].due_date})</p>` : ""}`}
    </div>`);
    wireTasks(box);
  } catch (e) { mount(box, errorState(e.message)); }
}

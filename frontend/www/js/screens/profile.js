import { api, apiBase, setApiBase, token } from "../api.js";
import { getPosition } from "../device.js";
import { t } from "../i18n.js";
import { $, busy, errorState, html, icon, input, mount, toast } from "../ui.js";
import { profileSteps } from "./profile-form.js";

export async function render(ctx) {
  const { view, state } = ctx;
  const p = state.profile;
  const val = (v, suffix = "") => (v == null || v === "" ? t("not_set") : `${typeof v === "boolean" ? t(v ? "yes" : "no") : t(String(v)) === String(v) ? v : t(String(v))}${suffix}`);
  mount(view, html`
    <section class="screen-head"><h1>${p.name || t("prof_title")}</h1><p>${[p.village, p.district, p.state].filter(Boolean).join(", ")}</p></section>
    <section class="card">
      <dl class="facts">
        <dt>${t("land_area")}</dt><dd class="num">${val(p.area_acres)}</dd>
        <dt>${t("soil_type")}</dt><dd>${val(p.soil_type)}</dd>
        <dt>${t("soil_quality")}</dt><dd>${val(p.soil_quality)}</dd>
        <dt>${t("ph")}</dt><dd class="num">${val(p.ph)}</dd>
        <dt>N / P / K</dt><dd class="num">${[p.nitrogen, p.phosphorus, p.potassium].map((x) => x ?? "–").join(" / ")}</dd>
        <dt>${t("groundwater")}</dt><dd>${p.groundwater ? t("gw_" + p.groundwater) : t("not_set")}</dd>
        <dt>${t("water_source")}</dt><dd>${val(p.water_source)}</dd>
        <dt>${t("method")}</dt><dd>${val(p.irrigation_method)}</dd>
        <dt>${t("budget")}</dt><dd>${t("budget_auto")}</dd>
        <dt>${t("tractor")}</dt><dd>${val(p.has_tractor)}</dd>
        <dt>${t("cattle_q")}</dt><dd>${val(p.has_cattle)}</dd>
        <dt>${t("experience")}</dt><dd class="num">${val(p.experience_years)}</dd>
      </dl>
      <button type="button" class="btn btn--block" id="edit">${t("edit")}</button>
    </section>
    <section id="editor"></section>
    <button type="button" class="btn btn--block" id="gps-update">${icon("pin")}${t("update_loc")}</button>
    <ul class="list">
      ${p.has_cattle ? html`<li><a class="link-row" href="#/cattle"><span class="link-row__icon">${icon("cow")}</span><span class="link-row__text"><strong>${t("t_cattle")}</strong><small>${t("t_cattle_d")}</small></span>${icon("chevron")}</a></li>` : ""}
      <li><a class="link-row" href="#/schemes"><span class="link-row__icon">${icon("landmark")}</span><span class="link-row__text"><strong>${t("t_schemes")}</strong><small>${t("t_schemes_d")}</small></span>${icon("chevron")}</a></li>
      <li><a class="link-row" href="#/sustainable"><span class="link-row__icon">${icon("recycle")}</span><span class="link-row__text"><strong>${t("t_sustain")}</strong><small>${t("t_sustain_d")}</small></span>${icon("chevron")}</a></li>
    </ul>
    <form class="form" id="srv">${input("server", t("server"), { type: "url", value: apiBase() || "", hint: t("server_hint"), inputmode: "url" })}
      <button class="btn" type="submit">${t("save")}</button></form>
    <button type="button" class="linkish" id="out">${t("sign_out")}</button>`);

  $("#edit").onclick = () => openEditor(ctx);
  $("#gps-update").onclick = async (e) => busy(e.currentTarget, async () => {
    try {
      const pos = await getPosition();
      // Also replace the village and district with the place at the GPS point (kept as they were if it cannot be found).
      const w = await api(`/api/farmer/where?lat=${pos.latitude}&lon=${pos.longitude}`).catch(() => ({}));
      await api("/api/farmer/profile", { method: "PUT", body: { latitude: pos.latitude, longitude: pos.longitude,
        ...(w.village ? { village: w.village } : {}), ...(w.district ? { district: w.district } : {}) } });
      await ctx.refreshProfile();
      toast(t("gps_ok"));
    } catch (err) { toast(err.message); }
  });
  $("#srv").onsubmit = (e) => {
    e.preventDefault();
    const v = e.target.server.value.trim();
    if (!/^https?:\/\/\S+$/.test(v)) return e.target.server.setAttribute("aria-invalid", "true");
    setApiBase(v);
    toast(t("saved"));
  };
  $("#out").onclick = () => { token.set(null); state.profile = null; ctx.go("onboarding"); };
}

function openEditor(ctx) {
  const box = $("#editor");
  const steps = profileSteps(ctx.state.profile);
  mount(box, html`<form class="card form" id="ef" novalidate>
    ${steps.map((s) => html`<h2 class="section">${t(s.title)}</h2>${s.fields(ctx.state.profile)}<hr>`)}
    <div id="eerr"></div>
    <div class="actions actions--row"><button type="button" class="btn" id="ecancel">${t("cancel")}</button><button type="submit" class="btn btn--primary">${t("save")}</button></div>
  </form>`);
  steps.forEach((s) => s.wire?.(box, ctx));
  box.scrollIntoView({ block: "start" });
  $("#ecancel").onclick = () => mount(box, "");
  $("#ef").onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.assign({}, ...steps.map((s) => s.read(e.target)));
    await busy(e.submitter, async () => {
      try {
        await api("/api/farmer/profile", { method: "PUT", body });
        await ctx.refreshProfile();
        toast(t("saved"));
        render(ctx);
      } catch (err) { mount($("#eerr"), errorState(err.message)); }
    });
  };
}

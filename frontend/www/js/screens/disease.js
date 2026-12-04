import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, errorState, fmtNum, html, icon, mount } from "../ui.js";

export async function render({ view, lang }) {
  let file = null;
  mount(view, html`
    <section class="screen-head"><h1>${t("dis_title")}</h1><p>${t("dis_sub")}</p></section>
    <p class="notice">${t("dis_covers")}</p>
    <form class="form" id="f">
      <label class="btn btn--block" for="photo">${icon("camera")}${t("take_photo")}</label>
      <input class="visually-hidden" type="file" id="photo" accept="image/jpeg,image/png,image/webp" capture="environment">
      <img class="photo-preview" id="preview" alt="" width="480" height="360" hidden>
      <button class="btn btn--primary btn--block" type="submit" id="go" disabled>${t("analyse")}</button>
    </form>
    <section id="out" aria-live="polite"></section>`);

  $("#photo").onchange = (e) => {
    file = e.target.files[0] || null;
    const img = $("#preview");
    if (file) { img.src = URL.createObjectURL(file); img.hidden = false; }
    $("#go").disabled = !file;
  };
  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    if (!file) return;
    const form = new FormData();
    form.append("image", file);
    form.append("language", lang);
    await busy(e.submitter, async () => {
      try { show(await api("/api/disease/detect", { method: "POST", form, timeout: 60000 })); }
      catch (err) { mount($("#out"), err.status === 503 ? html`<div class="state"><h2>${t("not_sure")}</h2><p>${err.message}</p></div>` : errorState(err.message)); }
    });
  };
}

function show(r) {
  const top = r.top.map((x) => html`<tr><td>${x.crop ? `${x.crop}: ` : ""}${x.disease}</td><td class="num">${fmtNum(x.probability * 100)}%</td></tr>`);
  const table = html`<div class="table-wrap"><table class="plain"><thead><tr><th>${t("possible")}</th><th>${t("confidence")}</th></tr></thead><tbody>${top}</tbody></table></div>`;
  if (r.status !== "confident") {
    return mount($("#out"), html`<article class="card"><div class="result-head"><h3>${t("not_sure")}</h3><span class="badge badge--warn">${t("not_sure")}</span></div>
      <p>${r.message}</p>${table}<h3>${t("next_steps")}</h3><ul class="bullets">${r.next_steps.map((s) => html`<li>${s}</li>`)}</ul></article>`);
  }
  const x = r.result;
  mount($("#out"), html`<article class="card">
    <p class="meta">${x.crop}</p>
    <div class="result-head"><h3>${x.healthy ? t("healthy") : x.disease}</h3><span class="badge ${x.healthy ? "badge--ok" : "badge--warn"} num">${fmtNum(r.top[0].probability * 100)}%</span></div>
    ${x.healthy ? "" : html`<p><strong>${t("symptoms")}:</strong> ${x.symptoms}</p>`}
    <h3>${t("prevention")}</h3><ul class="bullets">${x.prevention.map((s) => html`<li>${s}</li>`)}</ul>
    <h3>${t("next_steps")}</h3><ul class="bullets">${r.next_steps.map((s) => html`<li>${s}</li>`)}</ul>
    ${x.healthy ? "" : html`<p class="notice"><strong>${t("treatment_note")}:</strong> ${x.treatment_policy}</p>`}
    <details class="more"><summary>${t("confidence")}</summary><div>${table}<p class="label-src">${x.references.join(" | ")}</p></div></details>
  </article>`);
}

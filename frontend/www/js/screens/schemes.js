import { api, prefs } from "../api.js";
import { t } from "../i18n.js";
import { $, emptyState, errorState, html, icon, loading, mount, toast } from "../ui.js";
import { speak, stopSpeaking } from "../voice.js";

export async function render({ view, lang }) {
  const tab = prefs.get("agrimate.schemesTab") || "for_you";
  mount(view, html`
    <section class="screen-head"><h1>${t("sch_title")}</h1><p>${t("sch_sub")}</p></section>
    <div class="chips" role="tablist">
      ${["for_you", "all"].map((k) => html`<input type="radio" name="tab" id="tab-${k}" value="${k}" ${k === tab ? html`checked` : ""}><label for="tab-${k}">${t(k)}</label>`)}
    </div>
    <section id="list">${loading()}</section>`);
  view.querySelectorAll("input[name=tab]").forEach((r) => (r.onchange = () => { prefs.set("agrimate.schemesTab", r.value); render({ view, lang }); }));

  try {
    const r = await api(tab === "for_you" ? `/api/schemes/eligible?lang=${lang}` : `/api/schemes?lang=${lang}`);
    if (!r.items.length) return mount($("#list"), emptyState(t("for_you"), r.note || "–"));
    mount($("#list"), html`<div class="stack">
      ${r.note ? html`<p class="notice">${r.note}</p>` : ""}
      <div>${r.items.map((s, i) => html`<details class="more"><summary>${s.name}</summary><div>
        <dl class="facts">
          <dt>${t("objective")}</dt><dd>${s.objective}</dd>
          <dt>${t("eligibility")}</dt><dd>${s.eligibility}</dd>
          <dt>${t("benefits")}</dt><dd>${s.benefits}</dd>
          <dt>${t("apply")}</dt><dd>${s.apply}</dd>
          ${s.documents?.length ? html`<dt>${t("documents")}</dt><dd><ul class="bullets">${s.documents.map((d) => html`<li>${d}</li>`)}</ul></dd>` : ""}
          <dt>${t("source")}</dt><dd><a href="${s.official_source}" target="_blank" rel="noopener">${s.official_source.replace(/^https?:\/\//, "")}</a></dd>
          <dt>${t("verified")}</dt><dd>${s.last_verified || t("not_verified")}</dd>
        </dl>
        <button type="button" class="btn btn--small" data-say="${i}">${icon("speaker")}${t("read_aloud")}</button>
      </div></details>`)}</div>
      <p class="label-src">${r.disclaimer || ""}</p>
    </div>`);
    $("#list").querySelectorAll("[data-say]").forEach((b) => (b.onclick = async () => {
      const s = r.items[b.dataset.say];
      await stopSpeaking();
      if (!(await speak(`${s.name}. ${s.objective} ${s.benefits} ${s.apply}`, lang).catch(() => false))) toast(t("v_no_tts"));
    }));
  } catch (e) { mount($("#list"), errorState(e.message)); }
}

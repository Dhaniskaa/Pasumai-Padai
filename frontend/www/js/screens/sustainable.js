import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, errorState, html, icon, loading, mount, toast } from "../ui.js";
import { speak, stopSpeaking } from "../voice.js";

export async function render({ view, lang }) {
  mount(view, html`<section class="screen-head"><h1>${t("sus_title")}</h1><p>${t("sus_sub")}</p></section><section id="list">${loading()}</section>`);
  try {
    const r = await api(`/api/sustainable?lang=${lang}`);
    mount($("#list"), html`<div>${r.items.map((x, i) => html`<details class="more"><summary>${x.title}</summary><div>
      <p>${x.body}</p><p class="notice notice--warn"><strong>${t("caution")}:</strong> ${x.caution}</p>
      <button type="button" class="btn btn--small" data-say="${i}">${icon("speaker")}${t("read_aloud")}</button></div></details>`)}</div>
      <p class="label-src">${r.source}</p>`);
    $("#list").querySelectorAll("[data-say]").forEach((b) => (b.onclick = async () => {
      const x = r.items[b.dataset.say];
      await stopSpeaking();
      if (!(await speak(`${x.title}. ${x.body} ${x.caution}`, lang).catch(() => false))) toast(t("v_no_tts"));
    }));
  } catch (e) { mount($("#list"), errorState(e.message)); }
}

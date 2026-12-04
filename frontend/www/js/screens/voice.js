import { api } from "../api.js";
import { getLang, setLang, t } from "../i18n.js";
import { $, html, icon, mount, toast } from "../ui.js";
import { canListen, listen, speak, stopListening, stopSpeaking } from "../voice.js";

const EXAMPLES = {
  ta: ["இன்னிக்கு என்ன வேலை செய்யணும்?", "என் நெல் பயிருக்கு எப்போ தண்ணி விடணும்?", "எனக்கு அரசு மானியம் கிடைக்குமா?", "அறுவடை தானியத்தை மழையிலிருந்து எப்படி காப்பது?"],
  en: ["What farm work should I do today?", "Which crop suits my land?", "How can I reduce irrigation costs?", "How can I transport my harvest at a lower cost?"],
};

let thread = [];
const MAX_FILES = 4;
const LIMIT_MB = (type) => (type.startsWith("image/") ? 5 : type === "application/pdf" ? 10 : 1);
const ACCEPT = "image/jpeg,image/png,image/webp,image/gif,application/pdf,text/plain,text/csv,.txt,.csv,.md,.pdf";

export async function render({ view }) {
  const lang = getLang();
  mount(view, html`
    <section class="screen-head"><h1>${t("v_title")}</h1><p>${t("v_sub")}</p></section>
    <section class="card voice">
      <div class="mic-wrap"><button type="button" class="mic" id="mic" data-state="idle" aria-label="${t("v_tap")}">${icon("mic")}</button><span class="mic-ring"></span></div>
      <p class="voice__state" id="vstate" role="status">${t("v_tap")}</p>
      <div class="chips" role="group" aria-label="${t("language")}">
        <input type="radio" name="vlang" id="vl-ta" value="ta" ${lang === "ta" ? html`checked` : ""}><label for="vl-ta">தமிழ்</label>
        <input type="radio" name="vlang" id="vl-en" value="en" ${lang === "en" ? html`checked` : ""}><label for="vl-en">English</label>
      </div>
    </section>
    <div class="suggest" aria-label="Examples">${EXAMPLES[lang].map((q) => html`<button type="button" class="btn btn--small" data-q="${q}">${q}</button>`)}</div>
    <section class="chat" id="chat" aria-live="polite"></section>
    <div class="attach-list" id="files" aria-live="polite"></div>
    <form class="composer composer--attach" id="f">
      <label class="btn btn--icon" for="pick" title="${t("v_attach")}">${icon("clip", t("v_attach"))}</label>
      <input type="file" id="pick" accept="${ACCEPT}" multiple hidden>
      <input class="input" name="q" aria-label="${t("v_type")}" placeholder="${t("v_type")}" autocomplete="off" maxlength="1000">
      <button class="btn btn--primary btn--icon" type="submit" aria-label="${t("v_send")}">${icon("send")}</button>
    </form>`);

  const chat = $("#chat"), mic = $("#mic"), vstate = $("#vstate");
  const setState = (s) => { mic.dataset.state = s; vstate.textContent = { idle: t("v_tap"), listening: t("v_listening"), thinking: t("v_thinking"), speaking: t("v_speaking") }[s]; };
  const drawThread = () => {
    mount(chat, thread.map((m, i) => m.me ? html`<p class="msg msg--me">${m.text}${m.files?.length ? html`<small class="msg__files">📎 ${m.files.join(", ")}</small>` : ""}</p>` : html`<div class="msg msg--ai">
      <span>${m.text}</span>
      <div class="msg__foot"><span class="label-src">${m.mode === "llm" ? t("v_ai") : t("v_offline")}</span>
        <button type="button" class="btn btn--small" data-say="${i}">${icon("speaker")}${t("v_replay")}</button></div>
      ${m.sources?.length ? html`<details class="more"><summary>${t("v_sources")}</summary><div><ul class="bullets label-src">${m.sources.map((s) => html`<li>${s.title}: ${s.source}</li>`)}</ul></div></details>` : ""}
    </div>`).join(""));
    chat.querySelectorAll("[data-say]").forEach((b) => (b.onclick = () => say(thread[b.dataset.say])));
  };
  const say = async (m) => {
    await stopSpeaking();
    setState("speaking");
    const ok = await speak(m.text, m.lang).catch(() => false);
    if (!ok) toast(t("v_no_tts"));
    setState("idle");
  };
  let files = [];
  const drawFiles = () => {
    mount($("#files"), files.map((f, i) => html`<span class="attach-chip"><span>${f.name}</span><button type="button" data-unpick="${i}" aria-label="${t("remove")} ${f.name}">✕</button></span>`).join(""));
    $("#files").querySelectorAll("[data-unpick]").forEach((b) => (b.onclick = () => { files.splice(Number(b.dataset.unpick), 1); drawFiles(); }));
  };
  $("#pick").onchange = (e) => {
    for (const f of e.target.files) {
      if (files.length >= MAX_FILES) { toast(t("v_attach_max")); break; }
      if (f.size > LIMIT_MB(f.type) * 1024 * 1024) { toast(`${f.name}: ${t("v_attach_big")} ${LIMIT_MB(f.type)} MB`); continue; }
      files.push(f);
    }
    e.target.value = "";
    drawFiles();
  };

  const ask = async (q, channel) => {
    const l = getLang();
    const sending = channel === "voice" ? [] : files;
    if (sending.length) { files = []; drawFiles(); }
    thread.push({ me: true, text: q, files: sending.map((f) => f.name) });
    drawThread();
    setState("thinking");
    try {
      let r;
      if (sending.length) {
        const form = new FormData();
        form.append("question", q);
        form.append("language", l);
        sending.forEach((f) => form.append("files", f, f.name));
        r = await api("/api/assistant/ask", { method: "POST", form, timeout: 120000 });
      } else {
        r = await api(`/api/assistant/${channel}`, { method: "POST", body: { question: q, language: l }, timeout: 60000 });
      }
      const m = { text: r.answer, mode: r.mode, sources: r.sources, lang: l };
      thread.push(m);
      drawThread();
      chat.lastElementChild?.scrollIntoView({ block: "nearest" });
      if (channel === "voice") return say(m);
    } catch (e) {
      thread.push({ text: e.message, mode: "error", lang: l });
      drawThread();
    }
    setState("idle");
  };

  drawThread();
  view.querySelectorAll("input[name=vlang]").forEach((r) => (r.onchange = () => { setLang(r.value); window.dispatchEvent(new HashChangeEvent("hashchange")); }));
  view.querySelectorAll("[data-q]").forEach((b) => (b.onclick = () => ask(b.dataset.q, "chat")));
  $("#f").onsubmit = (e) => {
    e.preventDefault();
    const q = e.target.q.value.trim() || (files.length ? t("v_attach_default") : "");
    if (q) { e.target.q.value = ""; ask(q, "chat"); }
  };

  const sttOk = await canListen();
  if (!sttOk) { mic.disabled = true; vstate.textContent = t("v_no_stt"); }
  mic.onclick = async () => {
    if (mic.dataset.state === "listening") return stopListening();
    if (mic.dataset.state === "speaking") { await stopSpeaking(); return setState("idle"); }
    if (mic.dataset.state !== "idle") return;
    setState("listening");
    try {
      const heard = (await listen(getLang())).trim();
      if (!heard) { setState("idle"); return toast(t("v_no_stt")); }
      await ask(heard, "voice");
    } catch (e) {
      setState("idle");
      toast(e.message === "mic-denied" ? "Microphone permission denied." : t("v_no_stt"));
    }
  };
}

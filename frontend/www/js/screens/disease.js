import { api } from "../api.js";
import { t } from "../i18n.js";
import { $, busy, errorState, fmtNum, html, icon, mount, toast } from "../ui.js";

export async function render({ view, state, lang }) {
  let file = null;
  let stream = null;
  let previewUrl = null;

  const stopStream = () => {
    if (stream) {
      stream.getTracks().forEach((tr) => tr.stop());
      stream = null;
    }
    const camBox = $("#cam-box");
    const vid = $("#cam-video");
    if (vid) vid.srcObject = null;
    if (camBox) camBox.hidden = true;
  };

  state.cleanup = () => {
    stopStream();
    if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
  };

  const setFile = (f) => {
    file = f || null;
    const img = $("#preview");
    if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
    if (file) {
      previewUrl = URL.createObjectURL(file);
      img.src = previewUrl;
      img.hidden = false;
    } else {
      img.hidden = true;
    }
    $("#go").disabled = !file;
  };

  mount(view, html`
    <section class="screen-head"><h1>${t("dis_title")}</h1><p>${t("dis_sub")}</p></section>
    <p class="notice">${t("dis_covers")}</p>
    <form class="form" id="f">
      <div class="grid-2">
        <button type="button" class="btn btn--block" id="take-cam">${icon("camera")}${t("take_camera")}</button>
        <label class="btn btn--block" for="photo-upload">${icon("upload")}${t("upload_photo")}</label>
      </div>
      <input class="visually-hidden" type="file" id="photo-cam" accept="image/jpeg,image/png,image/webp" capture="environment">
      <input class="visually-hidden" type="file" id="photo-upload" accept="image/jpeg,image/png,image/webp">
      <div class="camera-box" id="cam-box" hidden>
        <video class="camera-video" id="cam-video" autoplay playsinline muted></video>
        <div class="actions actions--row">
          <button type="button" class="btn" id="cam-cancel">${t("cancel")}</button>
          <button type="button" class="btn btn--primary" id="cam-snap">${icon("camera")}${t("capture_photo")}</button>
        </div>
      </div>
      <img class="photo-preview" id="preview" alt="" width="480" height="360" hidden>
      <button class="btn btn--primary btn--block" type="submit" id="go" disabled>${t("analyse")}</button>
    </form>
    <section id="out" aria-live="polite"></section>`);

  $("#photo-upload").onchange = (e) => { stopStream(); setFile(e.target.files[0]); };
  $("#photo-cam").onchange = (e) => { stopStream(); setFile(e.target.files[0]); };

  $("#take-cam").onclick = async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      $("#photo-cam").click();
      return;
    }
    try {
      stopStream();
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
      const vid = $("#cam-video");
      vid.srcObject = stream;
      $("#cam-box").hidden = false;
    } catch {
      toast(t("camera_err"));
      $("#photo-cam").click();
    }
  };

  $("#cam-cancel").onclick = stopStream;
  $("#cam-snap").onclick = () => {
    const vid = $("#cam-video");
    if (!vid.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = vid.videoWidth;
    canvas.height = vid.videoHeight;
    canvas.getContext("2d").drawImage(vid, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      setFile(new File([blob], "leaf-photo.jpg", { type: "image/jpeg" }));
      stopStream();
    }, "image/jpeg", 0.92);
  };

  $("#f").onsubmit = async (e) => {
    e.preventDefault();
    if (!file) return;
    stopStream();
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

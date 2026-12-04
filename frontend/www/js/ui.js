import { t } from "./i18n.js";

// Escaping template: every ${value} is escaped unless wrapped in raw().
class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
export const raw = (s) => new Raw(s);
const escape = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const part = (v) => (v == null || v === false ? "" : v instanceof Raw ? v.s : Array.isArray(v) ? v.map(part).join("") : escape(v));
export function html(strings, ...vals) {
  return new Raw(strings.reduce((out, s, i) => out + s + (i < vals.length ? part(vals[i]) : ""), ""));
}

export const icon = (name, label) =>
  raw(`<svg ${label ? `role="img" aria-label="${escape(label)}"` : 'aria-hidden="true"'} focusable="false"><use href="#i-${name}"/></svg>`);

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function mount(el, content) { el.innerHTML = String(content); return el; }

export const loading = (kind = "") => html`<div class="skeleton ${kind}" aria-label="${t("loading")}"><span></span><span></span><span></span></div>`;

export const errorState = (message, retryId) => html`
  <div class="state well--error" role="alert">
    <p>${message}</p>
    ${retryId ? html`<button type="button" class="btn btn--small" id="${retryId}">${t("retry")}</button>` : ""}
  </div>`;

export const emptyState = (title, body, action) => html`
  <div class="state"><h2>${title}</h2><p>${body}</p>${action || ""}</div>`;

let toastTimer;
export function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("is-on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("is-on"), 3200);
}

let uid = 0;
// options: [[value, label]]; type radio or checkbox
export function chips(name, options, selected, { type = "radio", legend, hint } = {}) {
  const sel = new Set([].concat(selected ?? []).map(String));
  return html`<fieldset class="field"><legend>${legend}</legend>${hint ? html`<small>${hint}</small>` : ""}
    <div class="chips">${options.map(([v, label]) => {
      const id = `c${++uid}`;
      return html`<input type="${type}" name="${name}" id="${id}" value="${v}" ${sel.has(String(v)) ? raw("checked") : ""}><label for="${id}">${label}</label>`;
    })}</div></fieldset>`;
}

export function input(name, label, { type = "text", value, hint, required, min, max, step, inputmode, autocomplete, placeholder } = {}) {
  const id = `f${++uid}`;
  return html`<div class="field"><label for="${id}">${label}</label>
    <input class="input" id="${id}" name="${name}" type="${type}" ${value != null ? raw(`value="${escape(value)}"`) : ""}
      ${required ? raw("required") : ""} ${min != null ? raw(`min="${min}"`) : ""} ${max != null ? raw(`max="${max}"`) : ""}
      ${step != null ? raw(`step="${step}"`) : ""} ${inputmode ? raw(`inputmode="${inputmode}"`) : ""}
      autocomplete="${autocomplete || "off"}" ${placeholder ? raw(`placeholder="${escape(placeholder)}"`) : ""}>
    <small>${hint || ""}</small></div>`;
}

export function select(name, label, options, value) {
  const id = `f${++uid}`;
  return html`<div class="field"><label for="${id}">${label}</label>
    <select class="input" id="${id}" name="${name}">${options.map(([v, l]) => html`<option value="${v}" ${String(v) === String(value ?? "") ? raw("selected") : ""}>${l}</option>`)}</select>
    <small></small></div>`;
}

// Reads a form into an object: empty -> undefined, number inputs -> Number, checkbox groups -> arrays.
export function formValues(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name || el.disabled) continue;
    if (el.type === "checkbox") {
      const group = form.querySelectorAll(`input[type=checkbox][name="${el.name}"]`);
      if (group.length > 1) { out[el.name] ??= []; if (el.checked) out[el.name].push(el.value); }
      else out[el.name] = el.checked;
      continue;
    }
    if (el.type === "radio") { if (el.checked) out[el.name] = el.value; continue; }
    if (el.value === "") continue;
    out[el.name] = el.type === "number" ? Number(el.value) : el.value;
  }
  return out;
}

export async function busy(btn, fn) {
  if (btn.getAttribute("aria-busy") === "true") return;
  const label = btn.innerHTML;
  btn.setAttribute("aria-busy", "true");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner" aria-hidden="true"></span> ${escape(t("loading"))}`;
  try { return await fn(); } finally { btn.removeAttribute("aria-busy"); btn.disabled = false; btn.innerHTML = label; }
}

export const fmtNum = (n, d = 0) => (n == null ? "–" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: d }));
const money = (x, pre) => (x < 0 ? `−${pre}${fmtNum(-x)}` : `${pre}${fmtNum(x)}`);
export const fmtRange = (r, pre = "₹") => (r ? `${money(r[0], pre)} – ${money(r[1], pre)}` : "–");
export const fmtDate = (iso, year = false) => (iso ? new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) }) : "–");
export const todayISO = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };

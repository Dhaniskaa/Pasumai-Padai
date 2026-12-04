import { api, apiBase, token } from "./api.js";
import { getLang, setLang, t } from "./i18n.js";
import { $, errorState, html, icon, loading, mount } from "./ui.js";
import { stopSpeaking } from "./voice.js";

const TABS = [["home", "home", "tab_home"], ["crop", "sprout", "tab_crop"], ["storage", "barn", "tab_storage"], ["voice", "mic", "tab_voice"], ["profile", "user", "tab_profile"]];
const SUB = { market: "home", disease: "crop", irrigation: "home", plan: "home", transport: "storage", schemes: "home", sustainable: "home", cattle: "profile" };
const ROUTES = ["home", "crop", "storage", "voice", "profile", "onboarding", ...Object.keys(SUB)];

export const state = { profile: null };

export async function refreshProfile() {
  state.profile = await api("/api/farmer/profile");
  if (state.profile.language && state.profile.language !== getLang()) setLang(state.profile.language);
  return state.profile;
}

export const go = (route) => { location.hash = `#/${route}`; };

function renderShell(route) {
  const sub = SUB[route];
  const bare = route === "onboarding";
  $("#app").classList.toggle("is-bare", bare);
  mount($("#bar"), html`
    ${sub ? html`<a class="bar__back" href="#/${sub}">${icon("back")}${t("back")}</a>`
          : html`<a class="bar__brand" href="#/home" aria-label="AgriMate AI home">${icon("logo")}AgriMate</a>`}
    <button type="button" class="btn btn--small" id="lang-toggle" lang="${getLang() === "ta" ? "en" : "ta"}">${t("lang_switch")}</button>`);
  const tabs = $("#tabs");
  tabs.hidden = bare;
  const active = sub || route;
  mount(tabs, TABS.map(([r, ic, label]) => html`<a href="#/${r}" ${r === active ? html`aria-current="page"` : ""}>${icon(ic)}<span>${t(label)}</span></a>`).join(""));
  $("#lang-toggle").onclick = async () => {
    setLang(getLang() === "ta" ? "en" : "ta");
    if (token.get() && state.profile) api("/api/farmer/profile", { method: "PUT", body: { language: getLang() } }).catch(() => {});
    route_();
  };
}

async function route_() {
  stopSpeaking();
  let route = (location.hash.match(/^#\/([\w-]+)/) || [])[1] || "home";
  if (!ROUTES.includes(route)) route = "home";
  const view = $("#view");

  if (!apiBase() || !token.get()) route = "onboarding";
  else if (!state.profile) {
    renderShell(route);
    mount(view, loading("skeleton--card"));
    try { await refreshProfile(); } catch (e) {
      if (!token.get()) return route_();
      mount(view, errorState(e.message, "boot-retry"));
      $("#boot-retry").onclick = route_;
      return;
    }
  }
  if (route !== "onboarding" && state.profile && !state.profile.onboarded) route = "onboarding";

  renderShell(route);
  const mod = await import(`./screens/${route}.js`);
  view.scrollTop = 0;
  window.scrollTo(0, 0);
  await mod.render({ view, state, refreshProfile, go, lang: getLang() });
  view.focus({ preventScroll: true });
}

window.addEventListener("hashchange", route_);
route_();

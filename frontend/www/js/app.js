import { api, apiBase, prefs, token } from "./api.js";
import { getLang, setLang, t } from "./i18n.js";
import { $, errorState, html, icon, loading, mount } from "./ui.js";
import { stopSpeaking } from "./voice.js";

const TABS = [["home", "home", "tab_home"], ["crop", "sprout", "tab_crop"], ["storage", "barn", "tab_storage"], ["voice", "mic", "tab_voice"], ["profile", "user", "tab_profile"]];
const SUB = { market: "home", disease: "crop", irrigation: "home", plan: "home", transport: "storage", schemes: "home", sustainable: "home", cattle: "home" };
const ROUTES = ["home", "crop", "storage", "voice", "profile", "onboarding", ...Object.keys(SUB)];

export const state = { profile: null, onboardingBack: null, cleanup: null };

let historyStack = ["home"];
let goingBack = false;

function getTheme() {
  return prefs.get("agrimate.theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  const mode = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = mode;
  prefs.set("agrimate.theme", mode);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", mode === "dark" ? "#14101a" : "#6F388c");
}

applyTheme(getTheme());

export async function refreshProfile() {
  state.profile = await api("/api/farmer/profile");
  if (state.profile.language && state.profile.language !== getLang()) setLang(state.profile.language);
  return state.profile;
}

export const go = (route) => { location.hash = `#/${route}`; };

function goBack(route) {
  if (route === "onboarding" && state.onboardingBack) {
    state.onboardingBack();
    return;
  }
  goingBack = true;
  if (historyStack.length > 1) {
    historyStack.pop();
    go(historyStack[historyStack.length - 1]);
  } else {
    historyStack = ["home"];
    go("home");
  }
}

function renderShell(route) {
  const sub = SUB[route];
  const bare = route === "onboarding";
  const showBack = (route !== "home" && route !== "onboarding") || (route === "onboarding" && Boolean(state.onboardingBack));
  const theme = getTheme();
  $("#app").classList.toggle("is-bare", bare);
  mount($("#bar"), html`
    ${showBack ? html`<button type="button" class="bar__back" id="nav-back">${icon("back")}${t("back")}</button>`
               : html`<a class="bar__brand" href="#/home" aria-label="AgriMate AI home">${icon("logo")}AgriMate</a>`}
    <div class="bar__actions">
      <button type="button" class="btn btn--icon btn--small" id="theme-toggle"
        aria-label="${t(theme === "dark" ? "theme_to_light" : "theme_to_dark")}"
        title="${t(theme === "dark" ? "theme_to_light" : "theme_to_dark")}">
        ${icon(theme === "dark" ? "sun" : "moon")}
      </button>
      <button type="button" class="btn btn--small" id="lang-toggle" lang="${getLang() === "ta" ? "en" : "ta"}">${t("lang_switch")}</button>
    </div>`);
  const tabs = $("#tabs");
  tabs.hidden = bare;
  const active = sub || route;
  mount(tabs, TABS.map(([r, ic, label]) => html`<a href="#/${r}" ${r === active ? html`aria-current="page"` : ""}>${icon(ic)}<span>${t(label)}</span></a>`).join(""));
  const backBtn = $("#nav-back");
  if (backBtn) backBtn.onclick = () => goBack(route);
  $("#theme-toggle").onclick = () => {
    applyTheme(getTheme() === "dark" ? "light" : "dark");
    renderShell(route);
  };
  $("#lang-toggle").onclick = async () => {
    setLang(getLang() === "ta" ? "en" : "ta");
    if (token.get() && state.profile) api("/api/farmer/profile", { method: "PUT", body: { language: getLang() } }).catch(() => {});
    route_();
  };
}

async function route_() {
  stopSpeaking();
  if (state.cleanup) { try { state.cleanup(); } catch { /* ignore */ } state.cleanup = null; }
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

  if (route !== "onboarding") {
    state.onboardingBack = null;
    if (goingBack) {
      goingBack = false;
    } else if (route === "home") {
      historyStack = ["home"];
    } else if (historyStack.length >= 2 && historyStack[historyStack.length - 2] === route) {
      historyStack.pop();
    } else if (historyStack[historyStack.length - 1] !== route) {
      if (!historyStack.length) historyStack = ["home"];
      historyStack.push(route);
    }
  }

  renderShell(route);
  const mod = await import(`./screens/${route}.js`);
  view.scrollTop = 0;
  window.scrollTo(0, 0);
  await mod.render({ view, state, refreshProfile, go, lang: getLang(), renderShell: () => renderShell(route) });
  view.focus({ preventScroll: true });
}

window.addEventListener("hashchange", route_);
route_();

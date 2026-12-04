// Profile questions, shared by first-run onboarding and Profile > Edit.
import { api } from "../api.js";
import { getPosition } from "../device.js";
import { t } from "../i18n.js";
import { $, busy, chips, formValues, html, input, mount, toast } from "../ui.js";

const opts = (keys, prefix = "") => keys.map((k) => [k, t(prefix + k)]);
const yn = () => [["true", t("yes")], ["false", t("no")]];
const bool = (v) => (v === "true" ? true : v === "false" ? false : undefined);
const num = (v) => (v === undefined ? undefined : Number(v));

const LIVESTOCK = ["cow", "buffalo", "goat", "sheep", "hen", "duck", "fish", "pig", "bullock", "other"];

export const SOILS = ["red", "black", "alluvial", "laterite", "sandy", "clay_loam"];

const ALL = [
  {
    key: "you", title: "step_you",
    fields: (p) => html`
      ${chips("is_farmer", [["true", t("farmer_yes")], ["false", t("farmer_no")]], p.is_farmer === false ? "false" : "true", { legend: t("are_farmer") })}
      ${input("name", t("name"), { value: p.name, autocomplete: "name" })}
      ${input("experience_years", t("experience"), { type: "number", value: p.experience_years, min: 0, max: 90, inputmode: "numeric", hint: t("optional") })}`,
    read: (f) => { const v = formValues(f); return { is_farmer: bool(v.is_farmer), name: v.name ?? "", experience_years: v.experience_years }; },
  },
  {
    key: "place", title: "step_place",
    fields: (p) => html`
      <button type="button" class="btn btn--block" id="gps">${t("use_gps")}</button>
      <p class="meta" id="gps-state">${p.latitude != null ? `${t("gps_ok")}: ${p.latitude.toFixed(3)}, ${p.longitude.toFixed(3)}` : ""}</p>
      <div id="tn-status">${p.in_tamil_nadu === true ? html`<p class="notice notice--ok">${t("tn_ok")}</p>` : p.in_tamil_nadu === false ? html`<p class="notice notice--warn">${t("tn_out")}</p>` : ""}</div>
      ${input("village", t("village"), { value: p.village })}
      ${input("district", t("district"), { value: p.district })}
      <div class="field"><span class="field__label">${t("search_place")}</span>
        <div class="composer"><input class="input" id="place-q" aria-label="${t("search_place")}" autocomplete="off"><button type="button" class="btn" id="place-go">${t("search")}</button></div>
        <ul class="list" id="place-list"></ul></div>
      <input type="hidden" name="latitude" value="${p.latitude ?? ""}"><input type="hidden" name="longitude" value="${p.longitude ?? ""}"><input type="hidden" name="state" value="${p.state ?? "Tamil Nadu"}">`,
    wire: (view) => {
      const showTnStatus = (inTn, stateName) => {
        const el = $("#tn-status", view);
        if (!el) return;
        if (inTn === true) mount(el, html`<p class="notice notice--ok">${t("tn_ok")}</p>`);
        else if (inTn === false) mount(el, html`<p class="notice notice--warn">${t("tn_out")}${stateName ? ` (${stateName})` : ""}</p>`);
        else mount(el, "");
      };
      const setCoords = (lat, lon) => {
        $("input[name=latitude]", view).value = lat; $("input[name=longitude]", view).value = lon;
        $("#gps-state", view).textContent = `${t("gps_ok")}: ${lat.toFixed(3)}, ${lon.toFixed(3)}`;
      };
      // GPS replaces whatever village / district was typed before with the place found at the GPS point.
      const setPlace = (village, district, stateName) => {
        if (village) $("input[name=village]", view).value = village;
        if (district) $("input[name=district]", view).value = district;
        if (stateName) $("input[name=state]", view).value = stateName;
      };
      const verifyCoords = async (lat, lon, stateName, districtName) => {
        try {
          const qs = new URLSearchParams();
          if (lat != null && lon != null) { qs.set("lat", lat); qs.set("lon", lon); }
          if (stateName) qs.set("state", stateName);
          if (districtName) qs.set("district", districtName);
          const v = await api(`/api/farmer/verify-location?${qs.toString()}`);
          showTnStatus(v.in_tamil_nadu, stateName);
        } catch { /* non-blocking */ }
      };
      $("#gps", view).onclick = async (e) => busy(e.currentTarget, async () => {
        let pos;
        try { pos = await getPosition(); } catch (err) { return toast(err.message); }
        setCoords(pos.latitude, pos.longitude);
        try {
          const w = await api(`/api/farmer/where?lat=${pos.latitude}&lon=${pos.longitude}`);
          setPlace(w.village, w.district, w.state);
          if (w.village || w.district) $("#gps-state", view).textContent += ` · ${[w.village, w.district].filter(Boolean).join(", ")}`;
          showTnStatus(w.in_tamil_nadu, w.state);
        } catch (err) {
          toast(err.message);
          verifyCoords(pos.latitude, pos.longitude, null, null);
        }
      });
      $("#place-go", view).onclick = async () => {
        const q = $("#place-q", view).value.trim();
        if (q.length < 2) return;
        try {
          const found = await api(`/api/farmer/places?q=${encodeURIComponent(q)}`);
          mount($("#place-list", view), found.length ? found.map((f, i) => html`<li><button type="button" class="linkish" data-i="${i}">${[f.name, f.district, f.state].filter(Boolean).join(", ")}${f.in_tamil_nadu === false ? " ⚠" : ""}</button></li>`).join("") : html`<li class="meta">–</li>`);
          view.querySelectorAll("#place-list button").forEach((b) => (b.onclick = () => {
            const f = found[b.dataset.i];
            setCoords(f.latitude, f.longitude);
            setPlace(f.name, f.district, f.state || "Tamil Nadu");
            showTnStatus(f.in_tamil_nadu, f.state);
          }));
        } catch (e) { toast(e.message); }
      };
      $("input[name=district]", view).addEventListener("change", () => {
        const lat = $("input[name=latitude]", view).value;
        const lon = $("input[name=longitude]", view).value;
        const d = $("input[name=district]", view).value.trim();
        if (!lat && !lon && d) verifyCoords(null, null, null, d);
      });
    },
    read: (f) => { const v = formValues(f); return { village: v.village, district: v.district, state: v.state || "Tamil Nadu", latitude: num(v.latitude), longitude: num(v.longitude) }; },
  },
  {
    key: "land", title: "step_land", farmerOnly: true,
    fields: (p) => html`
      ${input("area_acres", t("land_area"), { type: "number", value: p.area_acres, min: 0.01, step: 0.01, inputmode: "decimal" })}
      ${chips("soil_type", [...opts(SOILS), ["", t("unknown")]], p.soil_type ?? "", { legend: t("soil_type") })}
      ${chips("soil_quality", [...opts(["good", "average", "poor"]), ["unknown", t("unknown")]], p.soil_quality, { legend: t("soil_quality") })}
      <details class="more" ${p.ph != null || p.nitrogen != null ? html`open` : ""}><summary>${t("npk_title")} (${t("optional")})</summary><div>
        <div class="grid-3">
          ${input("nitrogen", "N", { type: "number", value: p.nitrogen, min: 0, max: 500, inputmode: "decimal" })}
          ${input("phosphorus", "P", { type: "number", value: p.phosphorus, min: 0, max: 500, inputmode: "decimal" })}
          ${input("potassium", "K", { type: "number", value: p.potassium, min: 0, max: 500, inputmode: "decimal" })}
        </div>
        ${input("ph", t("ph"), { type: "number", value: p.ph, min: 0, max: 14, step: 0.1, inputmode: "decimal" })}
      </div></details>`,
    read: (f) => { const v = formValues(f); return { area_acres: v.area_acres, soil_type: v.soil_type || null, soil_quality: v.soil_quality, ph: v.ph, nitrogen: v.nitrogen, phosphorus: v.phosphorus, potassium: v.potassium }; },
  },
  {
    key: "water", title: "step_water", farmerOnly: true,
    fields: (p) => html`
      ${chips("groundwater", [...["good", "moderate", "poor", "none"].map((k) => [k, t("gw_" + k)]), ["unknown", t("unknown")]], p.groundwater, { legend: t("groundwater") })}
      ${chips("water_source", opts(["borewell", "open_well", "canal", "tank", "river", "rainfed"]), p.water_source, { legend: t("water_source") })}
      ${chips("irrigation_method", opts(["flood", "furrow", "sprinkler", "drip"]), p.irrigation_method, { legend: t("method") })}`,
    read: (f) => { const v = formValues(f); return { groundwater: v.groundwater, water_source: v.water_source, irrigation_method: v.irrigation_method }; },
  },
  {
    key: "means", title: "step_means",
    fields: (p) => html`
      <p class="meta">${t("budget_auto")}</p>
      ${chips("has_tractor", yn(), p.has_tractor == null ? null : String(p.has_tractor), { legend: t("tractor") })}
      ${input("machinery", t("machinery"), { value: p.machinery, hint: t("optional") })}
      ${chips("has_cattle", yn(), String(Boolean(p.has_cattle)), { legend: t("cattle_q") })}
      <div data-kinds ${p.has_cattle ? "" : "hidden"}>${chips("livestock_kinds", LIVESTOCK.map((k) => [k, t(k)]), p.livestock_kinds || [], { type: "checkbox", legend: t("lv_kinds_q"), hint: t("lv_kinds_hint") })}</div>`,
    wire: (box) => {
      const kinds = box.querySelector("[data-kinds]");
      box.querySelectorAll("[name=has_cattle]").forEach((r) => (r.onchange = () => (kinds.hidden = r.value !== "true" || !r.checked)));
    },
    read: (f) => {
      const v = formValues(f);
      const has = bool(v.has_cattle);
      return { has_tractor: bool(v.has_tractor), machinery: v.machinery, has_cattle: has, ...(has ? { livestock_kinds: [].concat(v.livestock_kinds || []) } : {}) };
    },
  },
];

export const profileSteps = (p) => ALL.filter((s) => !s.farmerOnly || p?.is_farmer !== false);

// API client. The backend URL is never hard-coded to localhost inside the Android app:
// on a phone the farmer (or demo operator) enters the server's LAN/deployment URL once.
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } },
};

export const isNative = () => Boolean(window.Capacitor?.isNativePlatform?.());

export function apiBase() {
  const saved = store.get("agrimate.apiBase");
  if (saved) return saved.replace(/\/+$/, "");
  // Browser demo served by FastAPI: same origin. Native app: must be configured.
  return !isNative() && location.protocol.startsWith("http") ? location.origin : null;
}
export const setApiBase = (url) => store.set("agrimate.apiBase", url ? url.trim().replace(/\/+$/, "") : null);

// shortcut: token in localStorage; move to @capacitor/preferences or secure storage for production.
export const token = { get: () => store.get("agrimate.token"), set: (t) => store.set("agrimate.token", t) };
export const prefs = store;

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export async function api(path, { method = "GET", body, form, timeout = 30000 } = {}) {
  const base = apiBase();
  if (!base) throw new ApiError(0, "Server address not set. Open Profile and enter the server address.");
  const headers = {};
  const t = token.get();
  if (t) headers.Authorization = `Bearer ${t}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  let res;
  try {
    res = await fetch(base + path, { method, headers, body: form ?? (body !== undefined ? JSON.stringify(body) : undefined), signal: ctrl.signal });
  } catch (e) {
    throw new ApiError(0, e.name === "AbortError" ? "The server took too long to reply." : "Cannot reach the AgriMate server. Check the internet and the server address.");
  } finally { clearTimeout(timer); }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401) token.set(null);
    const d = data?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => `${x.loc?.slice(-1)[0]}: ${x.msg}`).join("; ") : `Request failed (${res.status})`;
    throw new ApiError(res.status, msg);
  }
  return data;
}

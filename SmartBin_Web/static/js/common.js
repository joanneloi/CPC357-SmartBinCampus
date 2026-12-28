// Small helpers shared by every page.
import { language, t } from "./i18n.js";

const ZONE = "Asia/Kuala_Lumpur";
const day = (d) => d.toLocaleDateString("en-CA", { timeZone: ZONE });

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const clock = (at) => new Date(at).toLocaleTimeString("en-GB",
  { timeZone: ZONE, hour: "2-digit", minute: "2-digit" });

/** 16:59 today, "tomorrow 09:10", or "Wed 09:10". */
export function when(at, now = new Date()) {
  const d = new Date(at);
  if (day(d) === day(now)) return clock(d);
  if (day(d) === day(new Date(now.getTime() + 864e5))) return t("tomorrow", { time: clock(d) });
  const name = d.toLocaleDateString(language() === "ms" ? "ms-MY" : "en-GB",
    Math.abs(d - now) < 6 * 864e5 ? { timeZone: ZONE, weekday: "short" } : { timeZone: ZONE, day: "numeric", month: "short" });
  return `${name} ${clock(d)}`;
}

export async function api(path, data) {
  const r = await fetch(path, data === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
  const body = await r.json().catch(() => ({}));
  if (r.status === 401 && body.error === "login") location.href = `/login?next=${encodeURIComponent(location.pathname)}`;
  if (!r.ok) throw Object.assign(new Error(body.error || r.statusText), { status: r.status });
  return body;
}

export const COLOURS = { clean: "#12893b", near: "#e07b00", full: "#d1242f", offline: "#6b7785",
  plain: "#6b7785", pin: "#0b4ea2" };       // the last two only on the Manage page

let clip = 0;
/** A wheelie bin that fills up to its level, in the colour of its status. */
export function binIcon(level, status, width = 26) {
  const c = COLOURS[status], id = `lv${clip++}`;
  const top = 10, bottom = 32;
  const y = bottom - (bottom - top) * Math.min(100, Math.max(0, level ?? 0)) / 100;
  const mark = status === "full" ? '<path d="M13 15v8M13 27v.6" stroke="#fff" stroke-width="3.2" stroke-linecap="round"/>'
    : status === "offline" ? '<path d="M9.5 17l7 8m0-8l-7 8" stroke="#6b7785" stroke-width="2.6" stroke-linecap="round"/>' : "";
  return `<svg width="${width}" height="${width * 36 / 26}" viewBox="0 0 26 36" aria-hidden="true">
    <defs><clipPath id="${id}"><path d="M4 10h18l-1.8 22H5.8z"/></clipPath></defs>
    <path d="M10 1.5h6v3h8.5v4H22.6L20.6 33.5H5.4L3.4 8.5H1.5v-4H10z" fill="#fff" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>
    <path d="M10.5 2h5v3h8.5v3H2V5h8.500z" fill="${c}"/>
    <path d="M4 10h18l-1.8 22H5.8z" fill="#fff" stroke="${c}" stroke-width="1.8" stroke-linejoin="round"/>
    <rect clip-path="url(#${id})" x="3" y="${y}" width="20" height="${bottom - y}" fill="${status === "offline" ? "#ccd3da" : c}"/>${mark}
  </svg>`;
}

let timer;
export function toast(text, action, run) {
  document.querySelector(".toast")?.remove();
  clearTimeout(timer);
  const el = document.createElement("div");
  el.className = "toast";
  el.setAttribute("role", "status");
  el.innerHTML = `<span>${esc(text)}</span>${action ? `<button type="button">${esc(action)}</button>` : ""}`;
  el.querySelector("button")?.addEventListener("click", () => { el.remove(); run(); });
  document.body.append(el);
  timer = setTimeout(() => el.remove(), action ? 9000 : 4000);
}

/** The street map used on every page with a map. */
export function streets(map, onProblem = () => {}, onReady = () => {}) {
  map.attributionControl.setPrefix(false);
  let seen = false;
  return L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).on("tileload", () => { if (!seen) { seen = true; onReady(); } }).on("tileerror", () => { if (!seen) onProblem(); }).addTo(map);
}

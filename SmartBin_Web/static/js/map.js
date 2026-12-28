// The collection map: choose an area, see every bin, plan a route, drive, empty.
import { api, binIcon, clock, esc, streets, toast, when } from "./common.js";
import { language, languages, t } from "./i18n.js";
import { timeChart } from "./charts.js";

const STATUS = ["full", "near", "clean", "offline"];
const NEAR_ZOOM = 11;                       // closer than this, single bins are shown
const $ = (id) => document.getElementById(id);
const panel = $("panel");

const state = {
  data: null, area: "", bin: "", view: "browse", ahead: 0,
  show: new Set(STATUS), start: null, startKind: "centre", tapping: false,
  options: { pick: "soon", hours: 6, vehicle: "compactor", back: true },
  route: null, done: [], history: {}, question: "", answer: null,
};

// ---- remember the current route on this phone ----------------------------------
function remember() {
  try { localStorage.setItem("smartbin-route", JSON.stringify(state.route && { route: state.route, done: state.done })); } catch { /* private window */ }
}
function recall() {
  try {
    const saved = JSON.parse(localStorage.getItem("smartbin-route"));
    if (saved?.route?.stops?.length) { state.route = saved.route; state.done = saved.done; }
  } catch { /* nothing saved */ }
}

// ---- data ------------------------------------------------------------------------
const bins = () => state.data.bins;
const binOf = (id) => bins().find((b) => b.id === id);
const areaOf = (id) => state.data.areas.find((a) => a.id === id);
const inArea = () => bins().filter((b) => !state.area || b.area === state.area);
const level = (b) => (state.ahead && b.curve ? b.curve[state.ahead] : b.fill);
const status = (b) => {
  if (!state.ahead || !b.curve) return b.status;
  const v = level(b), m = state.data.limits;
  return v >= m.full ? "full" : v >= m.near ? "near" : "clean";
};
/** A real bin whose readings are arriving now. */
const sending = (b) => b.source === "thingspeak" && b.status !== "offline";
const counts = (list) => Object.fromEntries(STATUS.map((s) => [s, list.filter((b) => status(b) === s).length]));
const countText = (c) => t("count", c) + (c.offline ? t("count_off", c) : "");

async function load() {
  try {
    state.data = await api("/api/map");
    return true;
  } catch {
    toast(t("failed"));
    return false;
  }
}

// ---- map ---------------------------------------------------------------------------
const map = L.map("map", { zoomControl: true, minZoom: 4, maxZoom: 19, zoomSnap: 0.25 }).setView([4.2, 108.5], 6);
let tileSeen = false;
const tiles = streets(map, () => { $("notice").textContent = t("tiles"); $("notice").hidden = false; },
  () => { tileSeen = true; $("notice").hidden = true; });

map.createPane("states").style.zIndex = 250;
const routeLayer = L.layerGroup().addTo(map), leaders = L.layerGroup().addTo(map), marks = L.layerGroup().addTo(map);
let outlines;

async function drawStates() {
  const geo = await fetch("/static/geo/malaysia-states.geojson").then((r) => r.json());
  outlines = L.geoJSON(geo, { pane: "states", interactive: false }).addTo(map);
  styleStates();
  map.on("zoomend", styleStates);
}
function styleStates() {
  const far = map.getZoom() < NEAR_ZOOM;
  outlines?.setStyle({ color: "#0b4ea2", weight: far ? 1.2 : 1, opacity: far ? 0.7 : tileSeen ? 0 : 0.35, fillColor: "#fff", fillOpacity: tileSeen ? (far ? 0.25 : 0) : 0.85 });
}
tiles.on("load", styleStates);

/** Move icons apart on screen until none overlap; each keeps a line to its real place. */
function spread(items, gap) {
  const at = items.map((m) => ({ ...map.latLngToContainerPoint(m.where), m }));
  const home = at.map((p) => ({ x: p.x, y: p.y })), size = map.getSize();
  for (let round = 0; round < 60; round++) {
    let moved = false;
    for (let i = 0; i < at.length; i++) for (let j = i + 1; j < at.length; j++) {
      let dx = at[j].x - at[i].x, dy = at[j].y - at[i].y;
      let d = Math.hypot(dx, dy);
      if (d >= gap) continue;
      if (d < 0.01) { dx = Math.cos(i + j); dy = Math.sin(i + j); d = 1; }
      const push = (gap - d) / 2 + 0.2;
      at[i].x -= dx / d * push; at[i].y -= dy / d * push;
      at[j].x += dx / d * push; at[j].y += dy / d * push;
      moved = true;
    }
    if (!moved) break;
    at.forEach((p, i) => {                  // stay on screen if the real place is on screen
      if (home[i].x > 0 && home[i].x < size.x) p.x = Math.min(size.x - gap / 2, Math.max(gap / 2, p.x));
    });
  }
  return at.map((p, i) => ({ item: p.m, x: p.x, y: p.y, dx: p.x - home[i].x, dy: p.y - home[i].y }));
}

/** Choose a free side for each name; a name with no room is left out. */
function placeNames(items, [w, h], text) {
  const boxes = items.map((i) => [i.x - w / 2, i.y - h / 2, i.x + w / 2, i.y + h / 2]);
  const area = map.getSize();
  const free = (b, own) => b[0] > 4 && b[2] < area.x - 4 && boxes.every((o, k) => k === own || b[2] <= o[0] || b[0] >= o[2] || b[3] <= o[1] || b[1] >= o[3]);
  return items.map((i, own) => {
    const long = text(i.item).length * 7.2 + 4;
    const sides = {
      below: [i.x - long / 2, i.y + h / 2, i.x + long / 2, i.y + h / 2 + 16],
      right: [i.x + w / 2, i.y - 8, i.x + w / 2 + long + 4, i.y + 8],
      left: [i.x - w / 2 - long - 4, i.y - 8, i.x - w / 2, i.y + 8],
      above: [i.x - long / 2, i.y - h / 2 - 16, i.x + long / 2, i.y - h / 2],
    };
    const side = Object.keys(sides).find((k) => free(sides[k], own));
    if (side) boxes.push(sides[side]);
    return side;
  });
}

const donut = (c, total) => {
  const size = 46, r = 18, around = 2 * Math.PI * r;
  let at = 0;
  const arcs = STATUS.filter((s) => c[s]).map((s) => {
    const part = c[s] / total * around;
    const arc = `<circle class="is-${s}" cx="23" cy="23" r="${r}" fill="none" stroke="var(--c)" stroke-width="8" stroke-dasharray="${Math.max(0, part - 1.5)} ${around}" stroke-dashoffset="${-at}" transform="rotate(-90 23 23)"/>`;
    at += part;
    return arc;
  }).join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 46 46"><circle cx="23" cy="23" r="23" fill="#fff"/>${arcs}
    <text x="23" y="29" text-anchor="middle" font-size="16" font-weight="800" fill="#101820">${c.full}</text></svg>`;
};

function drawMarks() {
  marks.clearLayers();
  leaders.clearLayers();
  if (!state.data) return;
  const near = map.getZoom() >= NEAR_ZOOM;
  const items = near
    ? bins().filter((b) => state.show.has(status(b)) || b.id === state.bin).map((b) => ({ b, where: L.latLng(b.lat, b.lon) })).filter((i) => map.getBounds().pad(0.2).contains(i.where))
    : state.data.areas.map((a) => ({ a, where: L.latLng(a.lat, a.lon) }));
  const names = map.getZoom() >= 14;
  const size = near ? [28, 39] : [46, 46], [w, h] = size;
  const placed = spread(items, near ? 38 : 48);
  const sides = names || !near ? placeNames(placed, size, (i) => (i.b ?? i.a).name) : [];
  placed.forEach(({ item, dx, dy }, k) => {
    const name = sides[k] ? `<span class="name ${sides[k]}">${esc((item.b ?? item.a).name)}</span>` : "";
    if (Math.hypot(dx, dy) > 6) {
      const p = map.latLngToContainerPoint(item.where);
      leaders.addLayer(L.polyline([item.where, map.containerPointToLatLng([p.x + dx, p.y + dy])], { color: "#101820", weight: 1.5, interactive: false }));
      leaders.addLayer(L.circleMarker(item.where, { radius: 3, color: "#fff", weight: 1.5, fillColor: "#101820", fillOpacity: 1, interactive: false }));
    }
    let html, title;
    if (near) {
      const { b } = item, s = status(b), stop = state.route?.stops.findIndex((x) => x.id === b.id) ?? -1;
      title = `${b.name}: ${t(s)}${level(b) == null ? "" : `, ${Math.round(level(b))}%`}`;
      html = binIcon(level(b), s, w)
        + (stop >= 0 ? `<span class="num ${state.done.includes(b.id) ? "done" : ""}">${stop + 1}</span>` : "")
        + (b.source === "thingspeak" ? `<span class="tag ${sending(b) ? "" : "off"}">${t(sending(b) ? "tag_live" : "tag_off")}</span>` : name);
    } else {
      const list = bins().filter((b) => b.area === item.a.id), c = counts(list);
      title = `${item.a.name}: ${countText(c)}`;
      html = donut(c, list.length) + name;
    }
    const mark = L.marker(item.where, {
      title, alt: title, keyboard: true, riseOnHover: true, zIndexOffset: near && status(item.b) === "full" ? 500 : 0,
      icon: L.divIcon({ className: `mk ${near && item.b.id === state.bin ? "on" : ""}`, html, iconSize: [w, h], iconAnchor: [w / 2 - dx, h / 2 - dy] }),
    });
    mark.on("click", () => (near ? openBin(item.b.id) : openArea(item.a.id)));
    marks.addLayer(mark);
  });
}

function drawRoute() {
  routeLayer.clearLayers();
  const r = state.route;
  if (r && state.view === "route") {
    if (r.line) {
      const dash = r.real_roads ? null : "8 8";
      routeLayer.addLayer(L.polyline(r.line, { color: "#fff", weight: 9, opacity: 0.9, interactive: false }));
      routeLayer.addLayer(L.polyline(r.line, { color: "#0b4ea2", weight: 5, dashArray: dash, interactive: false }));
    }
    routeLayer.addLayer(L.marker(r.start, { interactive: false, keyboard: false, icon: L.divIcon({ className: "start-pin", iconSize: [20, 20] }) }));
  } else if (state.start && state.view === "route") {
    routeLayer.addLayer(L.marker(state.start, { interactive: false, keyboard: false, icon: L.divIcon({ className: "start-pin", iconSize: [20, 20] }) }));
  }
}

const room = () => ({ paddingTopLeft: [70, 75], paddingBottomRight: [60, 165] });
function frame() {
  const list = inArea();
  if (state.area && list.length) map.fitBounds(L.latLngBounds(list.map((b) => [b.lat, b.lon])), { ...room(), maxZoom: 16 });
  else map.fitBounds([[1.2, 99.6], [6.9, 119.3]], { paddingTopLeft: [50, 60], paddingBottomRight: [16, 110] });
}
map.on("zoomend moveend resize", drawMarks);
map.on("click", (e) => {
  if (!state.tapping) return;
  state.start = [e.latlng.lat, e.latlng.lng];
  state.tapping = false;
  $("map").style.cursor = "";
  drawRoute();
  draw();
});

// ---- moving between views --------------------------------------------------------------
function address() {
  const hash = state.bin ? `#${state.bin}` : state.area ? `#${state.area}` : "#";
  if (location.hash !== hash) history.replaceState(null, "", hash);
}
function openArea(id, move = true) {
  if (state.route && state.route.area !== id) { state.route = null; state.done = []; remember(); }
  Object.assign(state, { area: id, bin: "", view: "browse" });
  if (move) frame();
  refresh();
}
function openBin(id) {
  const b = binOf(id);
  state.from = state.view === "route" ? "route" : "browse";
  Object.assign(state, { bin: id, area: b.area, view: "bin" });
  const near = map.getZoom() >= 14 && map.getBounds().contains([b.lat, b.lon]);
  if (!near) map.setView([b.lat, b.lon], Math.max(15, map.getZoom()));
  refresh();
  panel.scrollTop = 0;
  if (window.innerWidth <= 860) panel.scrollIntoView();
  loadHistory(b);
}
async function loadHistory(b) {
  if (b.source !== "simulated") return;
  try { state.history[b.id] = await api(`/api/bin/${b.id}/history`); } catch { return; }
  if (state.bin === b.id) drawHistory();
}
function refresh() {
  address();
  chips();
  drawMarks();
  drawRoute();
  draw();
}

// ---- time slider ---------------------------------------------------------------------------
let playing;
function drawTime() {
  const h = state.ahead, at = new Date(+new Date(state.data.now) + h * 36e5);
  $("when").textContent = h ? t("predicted", { time: when(at, new Date(state.data.now)), h }) : t("now_at", { time: clock(at) });
  $("time").classList.toggle("ahead", h > 0);
  $("ahead").value = h;
  $("ahead").setAttribute("aria-valuetext", $("when").textContent);
  $("play").textContent = playing ? t("stop") : h ? t("back_now") : t("play");
}
function setAhead(h) {
  state.ahead = h;
  drawTime();
  chips();
  drawMarks();
  if (state.view === "browse") draw();
}
function stopPlaying() { clearInterval(playing); playing = null; }
$("ahead").addEventListener("input", (e) => { stopPlaying(); setAhead(+e.target.value); });
$("play").addEventListener("click", () => {
  if (playing) { stopPlaying(); drawTime(); return; }
  if (state.ahead) { setAhead(0); return; }
  playing = setInterval(() => {
    if (state.ahead >= 24) stopPlaying(); else state.ahead += 1;
    setAhead(state.ahead);
  }, 550);
  setAhead(1);
});

// ---- status buttons: legend and filter in one ------------------------------------------------
function chips() {
  const c = counts(inArea());
  $("chips").innerHTML = STATUS.map((s) => `<button type="button" data-s="${s}" aria-pressed="${state.show.has(s)}"><i class="dot is-${s}"></i>${t(s)} ${c[s]}</button>`).join("");
}
$("chips").addEventListener("click", (e) => {
  const s = e.target.closest("button")?.dataset.s;
  if (!s) return;
  if (state.show.has(s)) state.show.delete(s); else state.show.add(s);
  refresh();
});

// ---- panel: browse -----------------------------------------------------------------------------
function areaPicker() {
  const states = [...new Set(state.data.areas.map((a) => a.state))];
  return `<label class="noprint"><span>${t("area")}</span><select id="area"><option value="">${t("all")}</option>${states.map((s) => `<optgroup label="${esc(s)}">${state.data.areas.filter((a) => a.state === s).map((a) => `<option value="${a.id}" ${a.id === state.area ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</optgroup>`).join("")}</select></label>`;
}
function fullText(b) {
  const now = new Date(state.data.now);
  if (b.source === "thingspeak" && b.status === "offline") return b.at ? t("no_signal", { time: when(b.at) }) : t("not_ready");
  if (b.status === "offline") return t("no_signal", { time: when(b.at, now) });
  if (b.status === "full") return t("full_now");
  if (b.eta) return t("full_at", { time: when(b.eta, now) });
  return b.source === "thingspeak" ? t("no_prediction") : t("full_later");
}
const order = (a, b) => (state.ahead ? (level(b) ?? -1) - (level(a) ?? -1) : b.score - a.score) || a.id.localeCompare(b.id);

function askBox() {
  const a = state.answer;
  return `<form id="ask" class="ask"><label for="question">${t("ask")}</label>
    <div><input type="text" id="question" maxlength="200" autocomplete="off" placeholder="${esc(t("ask_hint"))}" value="${esc(state.question)}"><button class="btn">${t("ask_go")}</button></div>
    ${a ? `<div class="alert"><p>${esc(a.text)}</p>${a.examples.map((x) => `<button class="link" type="button" data-ask="${esc(x)}">${esc(x)}</button>`).join("")}</div>` : ""}</form>`;
}
async function ask(text) {
  state.question = text.trim();
  if (!state.question) return;
  try {
    const a = await api("/api/ask", { text: state.question, lang: language(), area: state.area || null });
    state.answer = a;
    stopPlaying();
    state.ahead = a.ahead;
    drawTime();
    if (a.area && a.area !== state.area) openArea(a.area);
    else refresh();
  } catch { toast(t("failed")); }
}

function browse() {
  const c = counts(inArea());
  if (!state.area) {
    const list = [...state.data.areas].map((a) => ({ a, c: counts(bins().filter((b) => b.area === a.id)) })).sort((x, y) => y.c.full - x.c.full || y.c.near - x.c.near);
    return `<div class="stack">${areaPicker()}${askBox()}
      <div class="sign"><div><h1>Malaysia</h1><p>${countText(c)}</p></div></div>
      <p class="muted">${t("choose")}</p>
      <ul class="rows areas">${list.map(({ a, c: n }) => `<li><button class="item" type="button" data-area="${a.id}">
        <span><span class="t">${esc(a.name)}</span> <span class="s">${esc(a.state)}</span><span class="bar">${STATUS.filter((s) => n[s]).map((s) => `<i class="is-${s}" style="flex:${n[s]}"></i>`).join("")}</span></span>
        <span class="v">${n.full}<span class="s"> ${t("full").toLowerCase()}</span></span></button></li>`).join("")}</ul></div>`;
  }
  const a = areaOf(state.area);
  const rain = a.rain && (a.rain.heavy ? `<div class="alert"><p>${t("rain_heavy", a.rain)}</p></div>` : `<p class="muted">${t("rain", a.rain)}</p>`);
  return `<div class="stack">${areaPicker()}${askBox()}
    <div class="sign"><div><h1>${esc(a.name)}</h1><p>${countText(c)}</p></div></div>
    ${rain || ""}
    <button class="btn main wide" type="button" data-do="plan">${t("plan")}</button>
    <div><h2>${t("bins_first")}</h2>
    <ul class="rows">${inArea().filter((b) => state.show.has(status(b))).sort(order).map((b) => `<li><button class="item" type="button" data-bin="${b.id}">
      ${binIcon(level(b), status(b), 26)}
      <span><span class="t">${esc(b.name)}</span>${b.source === "thingspeak" ? ` <span class="badge ${sending(b) ? "live" : ""}">${t(sending(b) ? "tag_live" : "tag_off")}</span>` : ""}<br><span class="s">${fullText(b)}${b.alerts.length ? ` <b>(!)</b>` : ""}</span></span>
      <span class="v">${level(b) == null ? "–" : `${Math.round(level(b))}%`}</span></button></li>`).join("")}</ul></div></div>`;
}

// ---- panel: one bin ----------------------------------------------------------------------------------
const mapsTo = (b) => `https://www.google.com/maps/dir/?api=1&destination=${b.lat},${b.lon}&travelmode=driving`;
const wazeTo = (b) => `https://waze.com/ul?ll=${b.lat},${b.lon}&navigate=yes`;

function reason(r) {
  if (r.code === "soon" && r.hours === 0) return t("r_soon0");
  if (r.code === "reports" && r.count === 1) return t("r_reports1");
  return t(`r_${r.code}`, r);
}
function binView() {
  const b = binOf(state.bin), now = new Date(state.data.now);
  const range = b.early && b.late && b.status !== "full" ? `<p class="muted small">${t("between", { a: when(b.early, now), b: when(b.late, now) })}</p>` : "";
  return `<div class="stack">
    <button class="link" type="button" data-do="back">&larr; ${state.from === "route" ? t("back") : esc(areaOf(b.area).name)}</button>
    <div><h1>${esc(b.name)}</h1><p class="muted">${b.id}, ${t(b.type)}, ${t("litres", { n: b.litres.toLocaleString("en") })}</p>
      <span class="badge ${sending(b) ? "live" : ""}">${t(b.source !== "thingspeak" ? "simulated" : sending(b) ? "live" : "live_off")}</span></div>
    <div class="hero">${binIcon(b.fill, b.status, 84)}<div><div class="big">${b.fill == null ? "–" : `${Math.round(b.fill)}%`}</div>
      <p><b>${fullText(b)}</b></p>${range}<p class="muted small">${b.collected ? t("collected", { time: when(b.collected, now) }) : t("never")}</p></div></div>
    ${b.alerts.map((x) => `<div class="alert ${x.code === "fire" ? "is-full" : "is-near"}"><p>${t(`a_${x.code}`, x)}</p></div>`).join("")}
    ${b.message && b.status === "offline" ? `<div class="alert"><p>${esc(b.message)}</p></div>` : ""}
    <div class="actions"><a class="btn main" href="${mapsTo(b)}" target="_blank" rel="noopener">${t("go")}</a>
      <a class="btn" href="${wazeTo(b)}" target="_blank" rel="noopener">${t("waze")}</a>
      <button class="btn" type="button" data-empty="${b.id}">${t("mark")}</button></div>
    ${b.reasons.length ? `<div class="why"><h3>${t("why")}: ${t(`pr_${b.priority}`)}</h3><p class="muted small">${t("points", { n: b.score })}</p>
      <ul>${b.reasons.map((r) => `<li><span>${reason(r)}</span><span class="meter"><i style="width:${Math.min(100, r.points / 45 * 100)}%"></i></span><b>${r.points}</b></li>`).join("")}</ul></div>` : ""}
    ${b.source === "simulated" ? `<div><h3>${t("forecast")}</h3><div id="history" class="muted">${t("loading")}</div></div>` : `<p><a href="/live?bin=${b.id}">${t("details")}</a></p>`}
    ${b.reports.length ? `<div><h3>${t("reports")}</h3><ul class="rows">${b.reports.map((r) => `<li style="padding:8px 0;display:flex;gap:12px;justify-content:space-between;align-items:center"><span>${t(`k_${r.kind}`)}<br><span class="s">${when(r.created_at, now)}${r.note ? `. ${esc(r.note)}` : ""}</span></span><button class="btn slim" type="button" data-close="${r.id}">${t("solved")}</button></li>`).join("")}</ul></div>` : ""}
    <p><a href="/report/${b.id}">${t("sticker")}</a></p></div>`;
}
function drawHistory() {
  const h = state.history[state.bin], box = $("history");
  if (!h || !box) return;
  const from = Date.now() - 48 * 36e5;
  box.className = "";
  timeChart(box, { readings: h.readings.filter((r) => +new Date(r[0]) > from), forecast: h.forecast, events: h.collections.filter((c) => +new Date(c) > from), height: 200 });
}

// ---- panel: route ------------------------------------------------------------------------------------------
function routeForm() {
  const o = state.options, pick = (v, text) => `<label class="check"><input type="radio" name="pick" value="${v}" ${o.pick === v ? "checked" : ""}>${text}</label>`;
  const hours = `<select id="hours" style="width:auto;min-height:34px;padding:3px 6px 1px" aria-label="Hours">${[3, 6, 12, 24].map((h) => `<option ${h === o.hours ? "selected" : ""}>${h}</option>`).join("")}</select>`;
  return `<div class="form">
    <label><span>${t("start")}</span><select id="start">${["centre", "me", "tap"].map((k) => `<option value="${k}" ${state.startKind === k ? "selected" : ""}>${t(`s_${k}`)}</option>`).join("")}</select></label>
    ${state.tapping ? `<div class="alert"><p>${t("tap")}</p></div>` : ""}
    <div class="field" role="radiogroup" aria-label="${t("which")}"><span>${t("which")}</span>${pick("full", t("p_full"))}${pick("soon", `<span>${t("p_soon", { h: "\u0000" }).replace("\u0000", hours)}</span>`)}${pick("all", t("p_all"))}</div>
    <label><span>${t("truck")}</span><select id="vehicle">${["compactor", "lorry", "van"].map((v) => `<option value="${v}" ${o.vehicle === v ? "selected" : ""}>${t(`v_${v}`)}</option>`).join("")}</select></label>
    <label class="check"><input type="checkbox" id="round" ${o.back ? "checked" : ""}>${t("round")}</label>
    <button class="btn main wide" type="button" data-do="make" ${state.busy || state.tapping ? "disabled" : ""}>${state.busy ? t("loading") : t("make")}</button></div>`;
}
/** Google Maps takes nine stops between start and end, so long routes open in parts. */
function wholeRoute() {
  const r = state.route, open = r.stops.filter((s) => !state.done.includes(s.id));
  if (!open.length) return "";
  const part = open.slice(0, r.back && open.length <= 9 ? 9 : 10), end = r.back && open.length <= 9 ? r.start : null;
  const pts = part.map((s) => { const b = binOf(s.id); return `${b.lat},${b.lon}`; });
  const last = end ? end.join(",") : pts.pop();
  const from = r.own_start && !state.done.length ? `&origin=${r.start.join(",")}` : "";
  const url = `https://www.google.com/maps/dir/?api=1${from}&destination=${last}${pts.length ? `&waypoints=${encodeURIComponent(pts.join("|"))}` : ""}&travelmode=driving`;
  return `<a class="btn main wide" href="${url}" target="_blank" rel="noopener">${part.length === open.length ? t("gmaps") : t("gmaps_part", { n: part.length })}</a>`;
}
function routeView() {
  const a = areaOf(state.area), r = state.route;
  const head = `<button class="link" type="button" data-do="back">&larr; ${esc(a.name)}</button><h1>${t("route", { area: esc(a.name) })}</h1>`;
  if (!r) return `<div class="stack">${head}${routeForm()}</div>`;
  if (!r.stops.length) return `<div class="stack">${head}<div class="alert"><p>${t("nothing")}</p></div>${routeForm()}</div>`;
  const next = r.stops.find((s) => !state.done.includes(s.id)), saved = r.all.km - r.km;
  return `<div class="stack">${head}
    <div class="total"><div><b>${r.stops.length}</b>${t(r.stops.length === 1 ? "stop1" : "stops")}</div><div><b>${r.km.toFixed(1)}</b>${t("km")}</div><div><b>${r.minutes}</b>${t("min")}</div></div>
    <p>${r.stops.length < r.all.stops ? t("saves", { km: saved.toFixed(1), min: r.all.minutes - r.minutes, n: r.all.stops }) : t("saves_none")}</p>
    ${r.real_roads ? "" : `<div class="alert"><p>${t("estimate")}</p></div>`}
    ${r.left.length ? `<div class="alert is-near"><p>${t("left", { names: r.left.map((id) => esc(binOf(id).name)).join(", ") })}</p></div>` : ""}
    ${next ? wholeRoute() : `<div class="alert is-clean"><p><b>${t("all_done")}</b></p></div>`}
    <ol class="stops">${r.stops.map((s, i) => {
      const b = binOf(s.id), done = state.done.includes(s.id);
      return `<li class="${done ? "done" : s === next ? "next" : ""}"><span class="n">${i + 1}</span><div>
        <button class="link" style="padding:0;color:inherit;text-align:left;font-weight:700" type="button" data-bin="${b.id}">${esc(b.name)}</button>
        <p class="small muted">${done ? t("emptied") : `${b.fill == null ? "" : `${Math.round(b.fill)}%, `}${t("arrive", { km: s.km.toFixed(1), time: clock(s.arrive) })}`}</p>
        ${done ? "" : `<div class="do"><a class="btn slim" href="${mapsTo(b)}" target="_blank" rel="noopener">${t("navigate")}</a><button class="btn slim" type="button" data-empty="${b.id}">${t("emptied")}</button></div>`}</div></li>`;
    }).join("")}</ol>
    <div class="two"><button class="btn" type="button" data-do="remake">${t("remake")}</button><button class="btn" type="button" data-do="end">${t("end_route")}</button></div></div>`;
}

const here = () => new Promise((ok) => {
  if (!navigator.geolocation || !window.isSecureContext) { ok(null); return; }
  navigator.geolocation.getCurrentPosition((p) => ok([p.coords.latitude, p.coords.longitude]), () => ok(null), { enableHighAccuracy: true, timeout: 10000 });
});
async function makeRoute() {
  state.busy = true;
  draw();
  if (state.startKind === "me") {
    state.start = await here();
    if (!state.start) { state.startKind = "centre"; toast(t("no_gps")); }
  }
  try {
    state.route = await api("/api/route", { area: state.area, start: state.start, ...state.options });
    state.done = [];
    remember();
    if (state.route.stops.length) map.fitBounds(L.latLngBounds([...state.route.line, state.route.start]), { ...room(), maxZoom: 16 });
  } catch (e) {
    toast(e.status === 400 ? e.message : t("failed"));
  }
  state.busy = false;
  refresh();
}

// ---- panel: events -----------------------------------------------------------------------------------------------
function draw() {
  if (!state.data) return;
  panel.innerHTML = state.view === "bin" ? binView() : state.view === "route" ? routeView() : browse();
  if (state.view === "bin") drawHistory();
}

async function empty(id) {
  const b = binOf(id);
  let saved;
  const trip = state.route?.stops.some((s) => s.id === id) ? state.route.trip : null;
  try { saved = await api("/api/collect", { bin_id: id, trip }); } catch { toast(t("failed")); return; }
  if (state.route?.stops.some((s) => s.id === id) && !state.done.includes(id)) state.done.push(id);
  remember();
  await load();
  refresh();
  if (state.bin === id) loadHistory(b);
  toast(t("marked", { name: b.name }), t("undo"), async () => {
    try { await api("/api/collect/undo", { id: saved.id }); } catch { toast(t("undo_late")); return; }
    state.done = state.done.filter((x) => x !== id);
    remember();
    await load();
    refresh();
    if (state.bin === id) loadHistory(b);
    toast(t("undone"));
  });
}

panel.addEventListener("submit", (e) => {
  e.preventDefault();
  ask($("question").value);
});
panel.addEventListener("input", (e) => { if (e.target.id === "question") state.question = e.target.value; });
panel.addEventListener("click", async (e) => {
  const el = e.target.closest("[data-area],[data-bin],[data-do],[data-empty],[data-close],[data-ask]");
  if (!el) return;
  const d = el.dataset;
  if (d.ask) ask(d.ask);
  else if (d.area) { state.answer = null; openArea(d.area); }
  else if (d.bin) openBin(d.bin);
  else if (d.empty) { el.disabled = true; empty(d.empty); }
  else if (d.close) { await api("/api/report/close", { id: +d.close }).catch(() => toast(t("failed"))); await load(); refresh(); }
  else if (d.do === "plan") { state.view = "route"; refresh(); }
  else if (d.do === "make") makeRoute();
  else if (d.do === "remake" || d.do === "end") {
    state.route = null; state.done = []; remember();
    if (d.do === "end") { state.view = "browse"; state.start = null; state.startKind = "centre"; }
    refresh();
  } else if (d.do === "back") {
    const back = state.view === "bin" ? state.from : "browse";
    Object.assign(state, { view: back, bin: "", tapping: false });
    refresh();
  }
});
panel.addEventListener("change", (e) => {
  const { id, name, value, checked } = e.target;
  if (id === "area") { state.answer = null; state.question = ""; openArea(value); }
  else if (name === "pick") state.options.pick = value;
  else if (id === "hours") { state.options.hours = +value; state.options.pick = "soon"; draw(); }
  else if (id === "vehicle") state.options.vehicle = value;
  else if (id === "round") state.options.back = checked;
  else if (id === "start") {
    state.startKind = value;
    state.start = null;
    state.tapping = value === "tap";
    $("map").style.cursor = state.tapping ? "crosshair" : "";
    drawRoute();
    draw();
  }
});

// ---- start -----------------------------------------------------------------------------------------------------------
function fromAddress() {
  const id = location.hash.slice(1);
  if (binOf(id)) openBin(id);
  else if (areaOf(id)) openArea(id);
  else { frame(); refresh(); }
}
languages(() => { if (state.data) { drawTime(); refresh(); } });
recall();
drawStates();
if (await load()) {
  drawTime();
  if (state.route && areaOf(state.route.area) && ["", state.route.area].includes(location.hash.slice(1))) {
    state.area = state.route.area;
    state.view = "route";
    frame();
    refresh();
  } else fromAddress();
}
window.addEventListener("hashchange", () => state.data && fromAddress());
setInterval(async () => {
  // never redraw under someone's finger: skip while a list is open or the slider plays
  if (document.hidden || playing || state.busy || ["SELECT", "INPUT"].includes(document.activeElement?.tagName)) return;
  if (await load()) { drawTime(); const y = panel.scrollTop; refresh(); panel.scrollTop = y; }
}, 30000);

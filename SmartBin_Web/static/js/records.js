// Collections marked by people, with totals per period and the trips behind them.
import { api, esc, toast, when } from "./common.js";

const $ = (id) => document.getElementById(id);
let data, all = false;

const day = (iso) => new Date(`${iso}T12:00:00+08:00`).toLocaleDateString("en-GB", { timeZone: "Asia/Kuala_Lumpur", day: "numeric", month: "short" });

function columns(rows) {
  const top = Math.max(4, ...rows.map((r) => r[1]));
  return `<div class="columns" role="img" aria-label="Bins emptied per day">${rows.map(([d, n], i) => `<div title="${day(d)}: ${n} emptied"><b>${n && (n === top || rows.length < 10) ? n : ""}</b><i style="height:${n / top * 110}px"></i><span>${rows.length < 10 || (rows.length - 1 - i) % 5 === 0 ? day(d) : ""}</span></div>`).join("")}</div>`;
}
function draw() {
  const { totals: s, rows, trips } = data, q = `area=${$("area").value}&days=${$("days").value}`;
  const fact = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`;
  const shown = all ? rows : rows.slice(0, 25);
  $("body").innerHTML = `<div class="page" style="padding:0">
    <dl class="facts">${fact("Bins emptied", s.emptied)}${fact("Average level when emptied", s.level == null ? "–" : `${s.level}%`)}${fact("Emptied below 40%", s.early)}${fact("Planned trips driven", s.trips)}${fact("Distance saved", `${s.km_saved.toFixed(1)} km`)}${fact("CO₂ saved, estimate", `${s.co2_saved.toFixed(1)} kg`)}</dl>
    <div class="box"><h2>Bins emptied per day</h2>${columns(data.per_day)}</div>
    <div class="box"><div class="head"><h2>Collections</h2><a class="btn slim" href="/api/records.csv?${q}">Download CSV</a></div>
      ${rows.length ? `<div class="scroll"><table><thead><tr><th>Time</th><th>Bin</th><th class="r">Level before</th><th>By</th><th>Trip</th><th>Data</th></tr></thead>
      <tbody>${shown.map((r) => `<tr><td>${when(r.at)}</td><td>${r.area ? `<a href="/#${r.bin}">${esc(r.name)}</a>` : esc(r.name)}</td><td class="r">${r.fill == null ? "–" : `${Math.round(r.fill)}%`}</td><td>${esc(r.by || "–")}</td><td>${r.trip ? `#${r.trip}` : "–"}</td><td>${r.real ? "Real" : "Simulated"}</td></tr>`).join("")}</tbody></table></div>
      ${rows.length > 25 ? `<button class="btn" id="more" type="button">${all ? "Show fewer" : `Show all ${rows.length}`}</button>` : ""}` : "<p>No bin was marked as emptied in this period. Crews do this on the map, with \"Mark as emptied\".</p>"}</div>
    <div class="box"><h2>Trips</h2>${trips.length ? `<div class="scroll"><table><thead><tr><th>Trip</th><th>Started</th><th>By</th><th class="r">Emptied</th><th class="r">Route</th><th class="r">All bins</th></tr></thead>
      <tbody>${trips.slice(0, 25).map((x) => `<tr><td>#${x.id}</td><td>${when(x.created_at)}</td><td>${esc(x.username)}</td><td class="r">${x.emptied} of ${x.stops}</td><td class="r">${x.km.toFixed(1)} km</td><td class="r">${x.all_km.toFixed(1)} km</td></tr>`).join("")}</tbody></table></div>` : "<p>No trip yet. A trip appears here after its first bin is marked as emptied.</p>"}
      <p class="muted small">"All bins" is the distance of a round to every bin in the area. The saving is the difference, for the part of the trip that was driven. CO₂ uses 2.4 kg per km.</p></div></div>`;
  $("more")?.addEventListener("click", () => { all = !all; draw(); });
}
async function load() {
  all = false;
  try { data = await api(`/api/records?area=${$("area").value}&days=${$("days").value}`); draw(); } catch { toast("The website did not answer. Check that it is still running."); }
}
$("area").addEventListener("change", load);
$("days").addEventListener("change", load);
load();

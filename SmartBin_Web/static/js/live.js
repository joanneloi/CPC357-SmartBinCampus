// The physical bin: live level, forecast, collection rounds and history.
import { api, binIcon, clock, esc, toast, when } from "./common.js";
import { timeChart } from "./charts.js";

const $ = (id) => document.getElementById(id);
const COLOUR = { live: "is-clean", warning: "is-near", error: "is-full", setup: "is-offline" };
let mode = "", span = "60", data, long = null;
let bin = new URLSearchParams(location.search).get("bin") || "BIN001";

const setup = () => bin !== "BIN001" ? `<div class="box"><h2>No channel yet</h2><p>A manager can add the ThingSpeak channel of this bin on the Manage page.</p></div>` : `<div class="box"><h2>Connect the ESP32</h2>
  <p>The website has no ThingSpeak channel yet, so there is nothing to show here. The simulated bins on the map work without it.</p>
  <ol style="list-style:decimal;padding-left:22px">
    <li>Copy <code>.streamlit/secrets.example.toml</code> to <code>.streamlit/secrets.toml</code>.</li>
    <li>Fill in the channel ID and the <b>Read</b> API key from ThingSpeak.</li>
    <li>Stop the website with Ctrl+C and start it again.</li></ol></div>`;

function status(fill, on) { return !on ? "offline" : fill >= 90 ? "full" : fill >= 60 ? "near" : "clean"; }

function draw() {
  const d = data;
  const body = $("body");
  if (!$("mode").options.length) $("mode").innerHTML = d.modes.map((m) => `<option>${esc(m)}</option>`).join("");
  $("mode").value = d.mode;
  $("mode").closest("label").hidden = !d.configured;
  $("name").textContent = `${d.bin}, ${d.name}`;
  $("which").hidden = d.bins.length < 2;
  $("bin").innerHTML = d.bins.map((b) => `<option value="${b.id}" ${b.id === d.bin ? "selected" : ""}>${b.id}, ${esc(b.name)}</option>`).join("");
  if (!d.configured) { body.innerHTML = setup(); return; }
  const fact = (k, v, text) => `<div><dt>${k}</dt><dd class="${text ? "text" : ""}">${v}</dd></div>`;
  body.innerHTML = `<div class="page" style="padding:0">
    <div class="state ${COLOUR[d.kind]}" role="status"><i class="dot"></i><b>${esc(d.message)}</b></div>
    <div class="cols">
      <div class="box"><div class="hero">${binIcon(d.fill, status(d.fill, d.live), 84)}
        <div><div class="big">${d.fill == null ? "–" : `${Math.round(d.fill)}%`}</div>
        <p class="muted">${d.at ? `${d.live ? "Measured" : "Last valid reading"} ${when(d.at)}` : "No valid reading yet"}</p></div></div></div>
      <div class="box"><h2>${esc(d.action)}</h2><p>Next round ${when(d.next_round)}. ${d.collected_at ? `Last emptied ${when(d.collected_at)}, ${esc(d.collected_how)}.` : "No collection recorded yet."}</p>
        <button class="btn main" id="empty" type="button" ${d.live && d.fill != null ? "" : "disabled"}>Mark as emptied</button></div>
    </div>
    <dl class="facts">${fact("Expected to reach 90%", d.live ? esc(d.full) : "Paused", true)}${fact("Filling rate", d.live && d.rate != null ? `${d.rate.toFixed(1)}% per min` : "–", true)}${fact("Priority", d.live ? esc(d.priority) : "Unknown", true)}${fact("Forecast status", d.live ? esc(d.reason) : "Paused", true)}${fact("Wi-Fi signal", d.signal ? `${esc(d.signal)} dBm` : "–", true)}</dl>
    <div class="box"><div class="head"><h2>Level</h2><label style="width:180px"><span>Show</span><select id="span">${[["30", "Last 30 minutes"], ["60", "Last 60 minutes"], ["0", "Last 3 hours"], ["day", "Last 24 hours"], ["week", "Last 7 days"]].map(([v, n]) => `<option value="${v}" ${v === span ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
      <p class="legend" ${span === "day" || span === "week" ? "hidden" : ""}><span>Measured</span><span class="ahead">Forecast</span><span class="ev">Emptied, detected by the sensor</span></p>
      <div id="chart"></div><p id="range" class="muted small"></p></div>
    <div class="cols">
      <div class="box"><h2>Collection rounds</h2><div class="scroll"><table><thead><tr><th>Round</th><th>Status</th><th>Why</th></tr></thead>
        <tbody>${d.rounds.map((r) => `<tr><td>${when(r.at)}</td><td><b>${esc(r.status)}</b></td><td>${esc(r.reason)}${r.fill == null ? "" : ` Level then: ${Math.round(r.fill)}%.`}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="box"><h2>Detected collections</h2>${d.events.length ? `<div class="scroll"><table><thead><tr><th>Time</th><th class="r">Before</th><th class="r">After</th></tr></thead><tbody>${[...d.events].reverse().map((e) => `<tr><td>${when(e.at)}</td><td class="r">${e.before}%</td><td class="r">${e.after}%</td></tr>`).join("")}</tbody></table></div>` : "<p>None in the loaded readings. A collection is a drop of 40% or more that stays low for three readings.</p>"}
        <p><a class="btn" href="/api/live.csv?bin=${bin}">Download readings (CSV)</a></p></div>
    </div></div>`;
  $("empty").addEventListener("click", empty);
  $("span").addEventListener("change", (e) => { span = e.target.value; long = null; draw(); });

  if (span === "day" || span === "week") { drawLong(); return; }
  const good = d.readings.filter((r) => r[1] != null);
  if (!good.length) return;
  const end = d.live ? Date.now() : +new Date(good.at(-1)[0]);
  const from = +span ? end - span * 60000 : 0;
  const shown = [];
  let last;
  for (const r of d.readings) {                        // break the line where messages are missing
    const at = +new Date(r[0]);
    if (at < from) continue;
    if (last && at - last > 60000) shown.push([new Date(last + 1000).toISOString(), null]);
    shown.push(r);
    last = at;
  }
  timeChart($("chart"), { readings: shown, forecast: d.forecast, events: d.events.map((e) => e.at), height: 280 });
  $("range").textContent = d.live || span === "0" ? "" : `The device is offline, so this is the last available period, ending ${when(good.at(-1)[0])}.`;
}

/** Longer periods come from the readings that the website has saved. */
async function drawLong() {
  try { long ??= await api(`/api/live/history?bin=${bin}&days=${span === "week" ? 7 : 1}`); } catch { return; }
  if (!$("chart")) return;
  if (long.readings.length < 2) { $("chart").textContent = "Not enough saved readings yet. The website saves them while it runs."; return; }
  timeChart($("chart"), { readings: long.readings, events: long.collections, height: 280, words: { measured: "Average" } });
  $("range").textContent = span === "week" ? "Average level per hour. Dashed lines: marked as emptied." : "Average level per 5 minutes. Dashed lines: marked as emptied.";
}

async function load() {
  try { data = await api(`/api/live?bin=${bin}&mode=${encodeURIComponent(mode)}`); } catch { toast("The website did not answer. Check that it is still running."); return; }
  draw();
}
async function empty() {
  try {
    const { id } = await api("/api/collect", { bin_id: bin });
    await load();
    toast(`${bin} marked as emptied`, "Undo", async () => { await api("/api/collect/undo", { id }).catch(() => toast("This can no longer be undone")); load(); });
  } catch { toast("The website did not answer. Check that it is still running."); }
}
$("mode").addEventListener("change", (e) => { mode = e.target.value; load(); });
$("bin").addEventListener("change", (e) => { bin = e.target.value; long = null; history.replaceState(null, "", `?bin=${bin}`); load(); });
await load();
setInterval(() => { long = null; if (!document.hidden && document.activeElement?.tagName !== "SELECT") load(); }, 20000);

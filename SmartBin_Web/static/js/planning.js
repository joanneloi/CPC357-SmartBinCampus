// Patterns, advice per bin, open problems, policy comparison and model quality.
import { api, esc, when } from "./common.js";
import { t } from "./i18n.js";

const $ = (id) => document.getElementById(id);
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const ADVICE = { two_days: "Every 2 days", daily: "Once a day", twice: "Twice a day", bigger: "Add or enlarge a bin" };
const PLANS = [["fixed", "Every bin, once a day"], ["fixed2", "Every bin, twice a day"], ["threshold", "Only bins at 80%, twice a day"], ["smart", "SmartBin prediction, twice a day"]];
let all = false, data, trial = null, trying = false;

const mix = (v) => { const c = (a, b) => Math.round(a + (b - a) * v); return `rgb(${c(234, 11)},${c(241, 78)},${c(250, 162)})`; };
const num = (v) => Number(v).toLocaleString("en");

function heat(h) {
  const top = Math.max(...h.flat(), 0.01);
  return `<div class="scroll"><div class="heat" role="img" aria-label="Waste added by hour and weekday"><span></span>${[...Array(24).keys()].map((x) => `<span class="h">${x % 3 ? "" : String(x).padStart(2, "0")}</span>`).join("")}
    ${h.map((row, d) => `<span class="d">${DAYS[d]}</span>${row.map((v, x) => `<i style="--h:${mix(v / top)}" title="${DAYS[d]} ${String(x).padStart(2, "0")}:00, ${v.toFixed(1)}% per bin"></i>`).join("")}`).join("")}</div></div>
    <p class="ramp">0% <i></i> ${top.toFixed(1)}% of a bin added in one hour</p>`;
}
function bars(p, key, unit) {
  const top = Math.max(...PLANS.map(([k]) => p[k][key]));
  return `<div class="bars">${PLANS.map(([k, n]) => `<div class="${k === "smart" ? "me" : ""}"><span>${n}</span><span class="b"><i style="width:${p[k][key] / top * 72}%"></i>${num(p[k][key])}${unit}</span></div>`).join("")}</div>`;
}
function impact(m) {
  const p = m.policies, s = p.smart, cut = (a, b) => Math.round((1 - a / b) * 100);
  return `<div class="box"><h2>Would prediction help? A replay of ${m.days} simulated days</h2>
    <p>The same waste, ${m.bins} simulated bins, four ways of working. Against visiting every bin twice a day, prediction makes ${cut(s.visits, p.fixed2.visits)}% fewer visits and drives ${cut(s.km, p.fixed2.km)}% less. Against one round a day it cuts the time bins stay full by ${cut(s.overflow_hours, p.fixed.overflow_hours)}%, but drives ${s.km > p.fixed.km ? `${-cut(s.km, p.fixed.km)}% more` : `${cut(s.km, p.fixed.km)}% less`} because there are two rounds.</p>
    <h3>Hours that bins stayed at 90% or more</h3>${bars(p, "overflow_hours", " h")}
    <h3>Visits to bins</h3>${bars(p, "visits", "")}
    <h3>Distance driven</h3>${bars(p, "km", " km")}
    <p class="muted small">Simulated bins and estimated road distances, not a field result.</p></div>`;
}
const time = (h) => `${String(h).padStart(2, "0")}:00`;
const versus = (a, b, less = "fewer") => { const d = Math.round((a / b - 1) * 100); return d === 0 ? "as many" : `${Math.abs(d)}% ${d < 0 ? less : "more"}`; };
function rounds(m) {
  const base = m.impact.policies.fixed, one = m.best_rounds["1"], two = m.best_rounds["2"];
  const row = (n, r, cls = "") => `<tr class="${cls}"><td>${n}</td><td class="r">${num(r.overflow_hours)}</td><td class="r">${num(r.visits)}</td><td class="r">${num(r.km)} km</td></tr>`;
  const pick = trial?.hours ?? [9, 18];
  const select = (i) => `<select aria-label="Round ${i + 1}">${i ? '<option value="">None</option>' : ""}${[...Array(24).keys()].map((h) => `<option value="${h}" ${pick[i] === h ? "selected" : ""}>${time(h)}</option>`).join("")}</select>`;
  return `<div class="box"><h2>When should the rounds be?</h2>
    <p>Suggested time for one round a day: <b>${time(one.hours[0])}</b>. Suggested times for two: <b>${two.hours.map(time).join(" and ")}</b>. The search used two earlier weeks; the numbers are from the ${one.days} test days.</p>
    <div class="scroll"><table><thead><tr><th>Rounds</th><th class="r">Hours full</th><th class="r">Visits</th><th class="r">Driving</th></tr></thead><tbody>
      ${row("Every bin at 07:00", base)}${row(`Every bin at ${time(one.hours[0])}`, one.fixed)}${row(`Prediction at ${time(one.hours[0])}`, one.smart, "best")}${row(`Prediction at ${two.hours.map(time).join(" and ")}`, two.smart, "best")}
      ${trial ? row(`Your times, every bin: ${trial.hours.map(time).join(", ")}`, trial.fixed) + row(`Your times, prediction: ${trial.hours.map(time).join(", ")}`, trial.smart, "best") : ""}</tbody></table></div>
    <p>Moving the round from 07:00 to ${time(one.hours[0])} alone gives ${versus(one.fixed.overflow_hours, base.overflow_hours)} hours full. Prediction at the same time then needs ${versus(one.smart.visits, one.fixed.visits)} visits and ${versus(one.smart.km, one.fixed.km, "less")} driving, with ${versus(one.smart.overflow_hours, one.fixed.overflow_hours)} hours full.</p>
    <form id="trial" class="inline"><label><span>First round</span>${select(0)}</label><label><span>Second</span>${select(1)}</label><label><span>Third</span>${select(2)}</label><button class="btn main" ${trying ? "disabled" : ""}>${trying ? "Working ..." : "Try these times"}</button></form></div>`;
}
function model(m) {
  const w = [["model", "SmartBin model"], ["average", "Average of the last 4 weeks"], ["linear", "Straight line from the last 3 h"]];
  return `<div class="box"><h2>How good is the prediction?</h2>
    <p>Tested on ${num(m.test_examples)} cases from ${m.test_from} to ${m.test_to}, weeks that the model did not see in training.</p>
    <div class="scroll"><table><thead><tr><th>Average error in fill level, looking ahead</th>${m.mae_by_hours.map((r) => `<th class="r">${r.hours} h</th>`).join("")}<th class="r">90% time</th></tr></thead>
    <tbody>${w.map(([k, n]) => `<tr class="${k === "model" ? "best" : ""}"><td>${n}</td>${m.mae_by_hours.map((r) => `<td class="r">${r[k].toFixed(1)}%</td>`).join("")}<td class="r">${m.eta_error_hours[k].mean.toFixed(1)} h</td></tr>`).join("")}</tbody></table></div>
    <p>The predicted window is meant to hold 80% of outcomes. In the test it held ${(m.window_coverage * 100).toFixed(0)}%. Sudden dumping: ${m.dumping.hits} of ${m.dumping.events} events found, ${m.dumping.alerts - m.dumping.hits} false ${m.dumping.alerts - m.dumping.hits === 1 ? "alarm" : "alarms"}.</p>
    <h3>What the model looks at most</h3>
    <div class="bars">${m.importance.slice(0, 5).map((r) => `<div><span>${esc(r.name[0].toUpperCase() + r.name.slice(1))}</span><span class="b"><i style="width:${Math.max(0.6, r.gain / m.importance[0].gain * 72)}%"></i>+${r.gain.toFixed(1)}</span></div>`).join("")}</div>
    <p class="muted small">Extra error, in % points, when that input is shuffled. The model is trained and tested on simulated history. It must be trained again on real readings before a city relies on it.</p></div>`;
}
function draw() {
  const d = data, area = $("area").value;
  const rows = all ? d.advice : d.advice.slice(0, 10);
  $("body").innerHTML = `<div class="page" style="padding:0">
    <dl class="facts"><div><dt>Bins</dt><dd>${d.tiles.bins}</dd></div><div><dt>Full now</dt><dd>${d.tiles.full}</dd></div><div><dt>Full within 6 h</dt><dd>${d.tiles.soon}</dd></div><div><dt>Open problems</dt><dd>${d.tiles.problems}</dd></div><div><dt>Public reports</dt><dd>${d.tiles.reports}</dd></div></dl>
    <div class="box"><h2>What the last ${d.days} days show</h2><ul class="findings">${d.findings.map((f) => `<li>${esc(f)}</li>`).join("")}</ul><p class="muted small">From the simulated bins only.</p></div>
    <div class="box"><h2>When waste comes in</h2>${heat(d.heat)}</div>
    <div class="box"><h2>How often to visit each bin</h2>
      <div class="scroll"><table><thead><tr><th>Bin</th><th>Place</th><th class="r">Waste per day</th><th class="r">On a busy day</th><th class="r">Hours full per day</th><th>Advice</th></tr></thead>
      <tbody>${rows.map((a) => `<tr><td><a href="/#${a.id}">${esc(a.name)}</a></td><td>${t(a.type)}</td><td class="r">${a.daily}%</td><td class="r">${a.busy}%</td><td class="r">${a.full_hours.toFixed(1)}</td><td><b>${ADVICE[a.advice]}</b></td></tr>`).join("")}</tbody></table></div>
      ${d.advice.length > 10 ? `<button class="btn" id="more" type="button">${all ? "Show fewer bins" : `Show all ${d.advice.length} bins`}</button>` : ""}
      <p class="muted small">100% means one full bin. A busy day is a day that only 1 in 10 days exceeds.</p></div>
    <div class="box"><h2>Problems to check</h2>${d.problems.length ? `<ul class="findings">${d.problems.map((p) => `<li><a href="/#${p.id}"><b>${esc(p.name)}</b></a>. ${p.alerts.map((a) => t(`a_${a.code}`, a)).join(" ")} ${p.reports.map((r) => `${t(`k_${r.kind}`)} (reported ${when(r.created_at)})${r.note ? `: ${esc(r.note)}` : ""}.`).join(" ")}</li>`).join("")}</ul>` : "<p>Nothing to check here now.</p>"}</div>
    ${impact(d.model.impact)}${rounds(d.model)}${model(d.model)}
    <p><a class="btn" href="/stickers${area ? `?area=${area}` : ""}">Print QR stickers for public reports</a></p></div>`;
  $("trial").addEventListener("submit", async (e) => {
    e.preventDefault();
    const hours = [...e.target.querySelectorAll("select")].map((x) => x.value).filter((v) => v !== "").map(Number);
    trial = { ...trial, hours }; trying = true;
    e.target.querySelector("button").disabled = true;
    e.target.querySelector("button").textContent = "Working ...";
    try { trial = await api("/api/timetable", { hours }); } catch { trial = null; }
    trying = false;
    const y = scrollY; draw(); scrollTo(0, y);
  });
  $("more")?.addEventListener("click", () => { all = !all; draw(); });
}
async function load() {
  try { data = await api(`/api/planning?area=${$("area").value}`); } catch { $("body").innerHTML = "<p>The website did not answer. Check that it is still running.</p>"; return; }
  all = false;
  draw();
}
$("area").addEventListener("change", load);
load();

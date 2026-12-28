// Add, move and remove bins on a map; accounts for crew and managers.
import { api, binIcon, esc, streets, toast } from "./common.js";
import { t } from "./i18n.js";

const $ = (id) => document.getElementById(id);
const form = $("bin"), f = form.elements;
const TYPES = ["campus", "food", "hospital", "mall", "market", "night_market", "park", "tourist", "transit"];
let data, editing = null, pin = null;

const map = L.map("map", { minZoom: 4, maxZoom: 19, zoomSnap: 0.25 }).fitBounds([[0.9, 99.6], [7.3, 119.3]]);
streets(map);
const marks = L.layerGroup().addTo(map);
f.type.innerHTML = TYPES.map((k) => `<option value="${k}">${t(k)}</option>`).join("");

const icon = (on) => L.divIcon({ className: `mk ${on ? "on" : ""}`, html: binIcon(on ? 100 : 45, on ? "pin" : "plain", 22), iconSize: [22, 30], iconAnchor: [11, 28] });

function drawMarks() {
  marks.clearLayers();
  for (const b of data.bins) {
    if (editing === b.id) continue;
    marks.addLayer(L.marker([b.lat, b.lon], { icon: icon(false), title: b.name, alt: b.name }).on("click", () => edit(b)));
  }
}
function setPin(lat, lon) {
  f.lat.value = (+lat).toFixed(6);
  f.lon.value = (+lon).toFixed(6);
  if (!pin) {
    pin = L.marker([lat, lon], { draggable: true, icon: icon(true), zIndexOffset: 1000, title: "Drag to move" }).addTo(map);
    pin.on("dragend", () => setPin(pin.getLatLng().lat, pin.getLatLng().lng));
  } else pin.setLatLng([lat, lon]);
}
function nearestArea(lat, lon) {
  const far = (a) => Math.hypot(a.lat - lat, a.lon - lon);
  const best = [...data.areas].sort((a, b) => far(a) - far(b))[0];
  return best && far(best) < 0.3 ? best.id : "new";       // about 30 km
}
function options() {
  const states = [...new Set(data.areas.map((a) => a.state))].sort();
  f.area.innerHTML = `${states.map((s) => `<optgroup label="${esc(s)}">${data.areas.filter((a) => a.state === s).map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("")}</optgroup>`).join("")}<option value="new">New area ...</option>`;
}
function show() {
  const real = f.source.value === "thingspeak", first = editing === "BIN001";
  $("new-area").hidden = f.area.value !== "new";
  $("channel").hidden = !real || first;
  $("own").hidden = !first;
  form.querySelectorAll("[name=source]").forEach((r) => { r.disabled = first; });
  $("title").textContent = editing ? `Change ${editing}` : "New bin";
  $("save").textContent = editing ? "Save changes" : "Add bin";
  $("cancel").textContent = editing ? "Cancel" : "Clear";
  $("remove").hidden = !editing || first;
  f.read_key.placeholder = editing && real ? "Saved. Leave empty to keep it" : "";
}
function reset() {
  editing = null;
  form.reset();
  pin?.remove();
  pin = null;
  $("error").textContent = "";
  drawMarks();
  show();
}
function edit(b) {
  reset();
  editing = b.id;
  for (const k of ["name", "area", "type", "source"]) f[k].value = b[k];
  if (![...f.litres.options].some((o) => +o.value === b.litres)) f.litres.add(new Option(b.litres, b.litres));
  f.litres.value = b.litres;
  f.channel_id.value = b.channel_id || "";
  setPin(b.lat, b.lon);
  map.setView([b.lat, b.lon], Math.max(15, map.getZoom()));
  drawMarks();
  show();
}
map.on("click", (e) => {
  const { lat, lng } = e.latlng;
  setPin(lat, lng);
  if (!editing) { f.area.value = nearestArea(lat, lng); if (map.getZoom() < 13) map.setView(e.latlng, 14); }
  show();
});
form.addEventListener("change", (e) => {
  if (["lat", "lon"].includes(e.target.name) && +f.lat.value && +f.lon.value) { setPin(f.lat.value, f.lon.value); map.panTo([f.lat.value, f.lon.value]); }
  show();
});
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  $("error").textContent = "";
  $("save").disabled = true;
  try {
    const was = editing, name = f.name.value;
    const body = Object.fromEntries(new FormData(form));
    if (was === "BIN001") body.source = "thingspeak";
    const { id } = await api("/api/bins", { ...body, id: was });
    await load();
    reset();
    toast(was ? `${name} saved` : `${name} added as ${id}`, "Show on map", () => { location.href = `/#${id}`; });
  } catch (err) { $("error").textContent = err.message; }
  $("save").disabled = false;
});
$("cancel").addEventListener("click", reset);
$("remove").addEventListener("click", async () => {
  const b = data.bins.find((x) => x.id === editing);
  if (!confirm(`Remove ${b.name} (${b.id})? Its records stay.`)) return;
  try { await api("/api/bins/remove", { id: b.id }); await load(); reset(); toast(`${b.name} removed`); } catch (err) { $("error").textContent = err.message; }
});

// ---- accounts ----
function drawUsers() {
  $("users").innerHTML = data.users.map((u) => `<tr><td><b>${esc(u.username)}</b>${u.username === data.me ? " (you)" : ""}</td><td>${u.role === "manager" ? "Manager" : "Crew"}</td>
    <td>${new Date(u.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</td><td class="r">${u.username === data.me ? "" : `<button class="btn slim" type="button" data-user="${esc(u.username)}">Remove</button>`}</td></tr>`).join("");
}
$("user").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("user-error").textContent = "";
  const body = Object.fromEntries(new FormData(e.target));
  try { await api("/api/users", body); e.target.reset(); await load(); toast(`Account ${body.name} saved`); } catch (err) { $("user-error").textContent = err.message; }
});
$("users").addEventListener("click", async (e) => {
  const name = e.target.closest("[data-user]")?.dataset.user;
  if (!name || !confirm(`Remove the account ${name}?`)) return;
  try { await api("/api/users/remove", { name }); await load(); toast(`Account ${name} removed`); } catch (err) { $("user-error").textContent = err.message; }
});

async function load() {
  data = await api("/api/manage");
  options();
  drawMarks();
  drawUsers();
}
await load();
show();

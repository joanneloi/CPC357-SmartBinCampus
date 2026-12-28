// The bell on every page: problems that the watcher found, newest first.
import { api, esc, when } from "./common.js";
import { t } from "./i18n.js";

const bell = document.getElementById("bell"), box = document.getElementById("notices"), unread = document.getElementById("unread");
const FIRST = ["fire", "lid", "not_emptied", "disagree", "jump", "offline", "damaged", "full"];
let data = { rows: [], seen: 0 };

function draw() {
  const fresh = data.rows.filter((n) => n.id > data.seen).length;
  unread.hidden = !fresh;
  unread.textContent = fresh > 99 ? "99+" : fresh;
  bell.setAttribute("aria-label", `${t("notices")}: ${fresh}`);
  const rows = [...data.rows].sort((a, b) => FIRST.indexOf(a.kind) - FIRST.indexOf(b.kind) || b.id - a.id);
  box.innerHTML = `<h2>${t("notices")}</h2>${rows.length ? `<ul class="rows">${rows.slice(0, 20).map((n) => `<li><a href="/#${n.bin_id}">
    <b>${esc(n.name)}</b> <span class="s">${esc(n.area)}, ${when(n.created_at)}</span><br>${t(`a_${n.kind}`, n.facts)}</a></li>`).join("")}</ul>${rows.length > 20 ? `<p class="muted small">${t("notices_more", { n: rows.length - 20 })}</p>` : ""}` : `<p>${t("no_notices")}</p>`}`;
}
async function load() {
  try { data = await api("/api/notices"); } catch { return; }
  if (box.hidden) draw();
}
function open(yes) {
  box.hidden = !yes;
  bell.setAttribute("aria-expanded", yes);
  const last = Math.max(0, ...data.rows.map((n) => n.id));
  if (yes && last > data.seen) { data.seen = last; api("/api/notices/seen", { id: last }).catch(() => {}); }
  draw();
}
bell.addEventListener("click", () => open(box.hidden));
document.addEventListener("click", (e) => {
  if (!box.hidden && (!e.target.closest("#notices, #bell") || e.target.closest("#notices a"))) open(false);
  const who = document.querySelector(".who");
  if (who.open && !e.target.closest(".who")) who.open = false;
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !box.hidden) { open(false); bell.focus(); } });
load();
setInterval(() => { if (!document.hidden) load(); }, 30000);

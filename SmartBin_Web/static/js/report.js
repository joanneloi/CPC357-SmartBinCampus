// The page a member of the public opens by scanning the QR code on a bin.
import { api } from "./common.js";
import { languages, t } from "./i18n.js";

const $ = (id) => document.getElementById(id);
const bin = document.querySelector("[data-bin]").dataset.bin;
let error = "";
const show = (key) => { error = key; $("error").textContent = key ? t(key) : ""; };

languages(() => show(error));
$("form").addEventListener("change", (e) => {
  if (e.target.name === "kind") { $("fire").hidden = e.target.value !== "fire"; show(""); }
});
$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const kind = new FormData(e.target).get("kind");
  if (!kind) { show("rep_choose"); return; }
  const button = e.target.querySelector("button");
  button.disabled = true;
  try {
    await api("/api/report", { bin_id: bin, kind, note: $("note").value });
    e.target.hidden = true;
    $("done").hidden = false;
    show("");
  } catch (err) { show(err.status === 429 ? "rep_wait" : "failed"); }
  button.disabled = false;
});
$("again").addEventListener("click", () => { $("form").reset(); $("form").hidden = false; $("done").hidden = true; $("fire").hidden = true; });

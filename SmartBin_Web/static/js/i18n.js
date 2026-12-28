// Words on the pages that crews and the public use, in English and Bahasa Malaysia.

const EN = {
  nav_map: "Map", nav_live: "Physical bin", nav_plan: "Planning", nav_records: "Records", nav_manage: "Manage", logout: "Log out",
  ask: "Ask a question", ask_go: "Ask", ask_hint: "Which bins are full tonight?",
  notices: "Notices", no_notices: "Nothing needs attention now.", notices_more: "and {n} more on the map",
  a_full: "Full, at {fill}%.", a_lid: "The lid has been open for more than a minute.", a_damaged: "Reported as broken.",
  full: "Full", near: "Nearly full", clean: "Clean", offline: "No signal",
  area: "Area", all: "All Malaysia", choose: "Choose an area here or on the map.",
  now: "Now", now_at: "Now, {time}", predicted: "Predicted for {time}, in {h} h",
  play: "Play next 24 h", stop: "Stop", back_now: "Back to now",
  count: "{full} full, {near} nearly full, {clean} clean",
  count_off: ", {offline} without signal",
  rain: "Rain in the next 6 h: {mm} mm, {chance}% chance",
  rain_heavy: "Heavy rain expected in the next 6 h: {mm} mm. Empty outdoor bins first.",
  plan: "Plan my route", bins_first: "Most urgent first",
  full_now: "Full now", full_at: "Full around {time}", full_later: "Not full in the next 2 days",
  between: "Between {a} and {b}, 8 times out of 10", no_signal: "No reading since {time}",
  not_ready: "Not connected yet", no_prediction: "No reliable prediction yet",
  back: "Back", back_all: "All areas", simulated: "Simulated bin", live: "Live sensor", live_off: "Real bin, no live data",
  tag_live: "LIVE", tag_off: "NO DATA",
  litres: "{n} litres", collected: "Last emptied {time}", never: "No collection recorded",
  go: "Go to this bin", waze: "Open in Waze", mark: "Mark as emptied", marked: "{name} marked as emptied",
  undo: "Undo", undone: "Undone", undo_late: "This can no longer be undone",
  why: "Why this priority", pr_critical: "Critical", pr_high: "High", pr_medium: "Medium", pr_low: "Low", pr_unknown: "Unknown",
  points: "{n} of 100 points",
  r_fill: "{fill}% full", r_soon: "Reaches 90% in {hours} h", r_soon0: "Has reached 90%",
  r_reports1: "1 public report", r_reports: "{count} public reports",
  r_food: "Food waste smells and attracts pests", r_rain: "Heavy rain coming, {mm} mm",
  a_jump: "Sudden dumping: {added}% added in one hour, about {hours} h ago. Usual for that hour: {usual}%.",
  a_offline: "The sensor has stopped sending. Check the battery and the signal.",
  a_disagree: "{count} people report overflow but the sensor says {fill}%. Check the sensor.",
  a_fire: "Someone reported fire or smoke. Call 999.",
  a_not_emptied: "Marked as emptied, but the sensor still reads {fill}%.",
  forecast: "Last 2 days and next 2 days", loading: "Loading ...",
  reports: "Public reports", solved: "Solved", sticker: "Public report page for this bin", details: "Open the live page of this bin",
  k_overflow: "Overflowing", k_smell: "Bad smell", k_litter: "Rubbish around the bin", k_damaged: "Broken bin or lid", k_fire: "Fire or smoke",
  route: "Route in {area}", start: "Start from", s_centre: "Centre of the area", s_me: "My location", s_tap: "A point I tap on the map",
  tap: "Tap the map where the truck starts.", which: "Bins to empty",
  p_full: "Full bins only", p_soon: "Full now or within {h} h", p_all: "Every bin in the area",
  truck: "Vehicle", v_compactor: "Compactor truck", v_lorry: "Open lorry, 5,000 L", v_van: "Van, 3,000 L",
  round: "Come back to the start", make: "Make the route", remake: "Change the route",
  stop1: "stop", stops: "stops", km: "km", min: "min",
  saves: "{km} km and {min} min less than visiting all {n} bins.", saves_none: "This visits every bin in the area.",
  estimate: "Road service not reached. Distances are estimates and lines are straight.",
  nothing: "No bin needs emptying with these choices. Choose more hours or every bin.",
  left: "Does not fit in this trip: {names}.", gmaps: "Open the whole route in Google Maps",
  gmaps_part: "Open the next {n} stops in Google Maps",
  arrive: "{km} km, arrive {time}", next: "Next stop", navigate: "Go", emptied: "Emptied", all_done: "All stops emptied.",
  end_route: "End this route",
  no_gps: "Your location is not available. The route starts from the centre of the area.",
  tiles: "The street map needs internet. Bins and predictions still work.",
  failed: "The website did not answer. Check that it is still running.",
  tomorrow: "tomorrow {time}",
  rep_title: "What is wrong with this bin?", rep_note: "Anything else? (optional)", rep_send: "Send report",
  rep_choose: "Choose one problem first.", rep_thanks: "Report sent. Thank you.",
  rep_after: "The collection crew sees it on their map now.", rep_wait: "You have just reported this bin. Please wait a minute.",
  rep_fire: "If you see fire, call 999 first.", rep_again: "Report something else",
  rep_status: "The sensor says {fill}% full.",
  campus: "Campus", food: "Food area", hospital: "Hospital", mall: "Shops", market: "Market", night_market: "Night market",
  park: "Park", tourist: "Tourist spot", transit: "Transport",
};

const MS = {
  nav_map: "Peta", nav_live: "Tong fizikal", nav_plan: "Perancangan", nav_records: "Rekod", nav_manage: "Urus", logout: "Log keluar",
  ask: "Tanya soalan", ask_go: "Tanya", ask_hint: "Tong mana penuh malam ini?",
  notices: "Pemberitahuan", no_notices: "Tiada perkara yang perlu perhatian sekarang.", notices_more: "dan {n} lagi pada peta",
  a_full: "Penuh, {fill}%.", a_lid: "Penutup terbuka lebih daripada seminit.", a_damaged: "Dilaporkan rosak.",
  full: "Penuh", near: "Hampir penuh", clean: "Bersih", offline: "Tiada isyarat",
  area: "Kawasan", all: "Seluruh Malaysia", choose: "Pilih kawasan di sini atau pada peta.",
  now: "Sekarang", now_at: "Sekarang, {time}", predicted: "Ramalan untuk {time}, {h} jam lagi",
  play: "Main 24 jam akan datang", stop: "Henti", back_now: "Kembali ke sekarang",
  count: "{full} penuh, {near} hampir penuh, {clean} bersih",
  count_off: ", {offline} tiada isyarat",
  rain: "Hujan dalam 6 jam: {mm} mm, kebarangkalian {chance}%",
  rain_heavy: "Hujan lebat dijangka dalam 6 jam: {mm} mm. Kosongkan tong luar dahulu.",
  plan: "Rancang laluan saya", bins_first: "Paling segera dahulu",
  full_now: "Sudah penuh", full_at: "Penuh sekitar {time}", full_later: "Tidak penuh dalam 2 hari",
  between: "Antara {a} dan {b}, 8 daripada 10 kali", no_signal: "Tiada bacaan sejak {time}",
  not_ready: "Belum disambungkan", no_prediction: "Belum ada ramalan yang boleh dipercayai",
  back: "Kembali", back_all: "Semua kawasan", simulated: "Tong simulasi", live: "Sensor langsung", live_off: "Tong sebenar, tiada data langsung",
  tag_live: "LIVE", tag_off: "TIADA DATA",
  litres: "{n} liter", collected: "Kali terakhir dikosongkan {time}", never: "Tiada rekod kutipan",
  go: "Pergi ke tong ini", waze: "Buka di Waze", mark: "Tanda sudah dikosongkan", marked: "{name} ditanda sudah dikosongkan",
  undo: "Buat asal", undone: "Telah dibatalkan", undo_late: "Tidak boleh dibatalkan lagi",
  why: "Sebab keutamaan ini", pr_critical: "Kritikal", pr_high: "Tinggi", pr_medium: "Sederhana", pr_low: "Rendah", pr_unknown: "Tidak diketahui",
  points: "{n} daripada 100 mata",
  r_fill: "{fill}% penuh", r_soon: "Mencapai 90% dalam {hours} jam", r_soon0: "Sudah mencapai 90%",
  r_reports1: "1 laporan awam", r_reports: "{count} laporan awam",
  r_food: "Sisa makanan berbau dan menarik haiwan perosak", r_rain: "Hujan lebat akan turun, {mm} mm",
  a_jump: "Longgokan mendadak: {added}% bertambah dalam satu jam, kira-kira {hours} jam lalu. Biasanya {usual}%.",
  a_offline: "Sensor berhenti menghantar data. Periksa bateri dan isyarat.",
  a_disagree: "{count} orang melaporkan sampah melimpah tetapi sensor menunjukkan {fill}%. Periksa sensor.",
  a_fire: "Ada laporan api atau asap. Hubungi 999.",
  a_not_emptied: "Ditanda sudah dikosongkan, tetapi sensor masih membaca {fill}%.",
  forecast: "2 hari lepas dan 2 hari akan datang", loading: "Memuatkan ...",
  reports: "Laporan awam", solved: "Selesai", sticker: "Halaman laporan awam untuk tong ini", details: "Buka halaman langsung tong ini",
  k_overflow: "Sampah melimpah", k_smell: "Bau busuk", k_litter: "Sampah di sekeliling tong", k_damaged: "Tong atau penutup rosak", k_fire: "Api atau asap",
  route: "Laluan di {area}", start: "Mula dari", s_centre: "Pusat kawasan", s_me: "Lokasi saya", s_tap: "Titik yang saya ketik pada peta",
  tap: "Ketik peta di tempat lori bermula.", which: "Tong untuk dikosongkan",
  p_full: "Tong penuh sahaja", p_soon: "Penuh sekarang atau dalam {h} jam", p_all: "Semua tong di kawasan ini",
  truck: "Kenderaan", v_compactor: "Lori pemampat", v_lorry: "Lori terbuka, 5,000 L", v_van: "Van, 3,000 L",
  round: "Kembali ke tempat mula", make: "Buat laluan", remake: "Tukar laluan",
  stop1: "hentian", stops: "hentian", km: "km", min: "min",
  saves: "Kurang {km} km dan {min} min berbanding melawat semua {n} tong.", saves_none: "Laluan ini melawat semua tong di kawasan ini.",
  estimate: "Perkhidmatan jalan tidak dapat dihubungi. Jarak ialah anggaran dan garisan adalah lurus.",
  nothing: "Tiada tong perlu dikosongkan dengan pilihan ini. Pilih lebih banyak jam atau semua tong.",
  left: "Tidak muat dalam perjalanan ini: {names}.", gmaps: "Buka seluruh laluan di Google Maps",
  gmaps_part: "Buka {n} hentian seterusnya di Google Maps",
  arrive: "{km} km, tiba {time}", next: "Hentian seterusnya", navigate: "Pergi", emptied: "Dikosongkan", all_done: "Semua hentian telah dikosongkan.",
  end_route: "Tamatkan laluan ini",
  no_gps: "Lokasi anda tidak dapat dikesan. Laluan bermula dari pusat kawasan.",
  tiles: "Peta jalan memerlukan internet. Tong dan ramalan masih berfungsi.",
  failed: "Laman web tidak menjawab. Pastikan ia masih berjalan.",
  tomorrow: "esok {time}",
  rep_title: "Apakah masalah tong ini?", rep_note: "Ada maklumat lain? (pilihan)", rep_send: "Hantar laporan",
  rep_choose: "Pilih satu masalah dahulu.", rep_thanks: "Laporan dihantar. Terima kasih.",
  rep_after: "Pasukan kutipan melihatnya pada peta mereka sekarang.", rep_wait: "Anda baru sahaja melaporkan tong ini. Sila tunggu seminit.",
  rep_fire: "Jika anda nampak api, hubungi 999 dahulu.", rep_again: "Laporkan masalah lain",
  rep_status: "Sensor menunjukkan {fill}% penuh.",
  campus: "Kampus", food: "Kawasan makanan", hospital: "Hospital", mall: "Kedai", market: "Pasar", night_market: "Pasar malam",
  park: "Taman", tourist: "Tempat pelancong", transit: "Pengangkutan",
};

let lang = "en";
// pages without the EN/BM switch are in English only
try { if (document.querySelector("[data-lang]") && localStorage.getItem("smartbin-lang") === "ms") lang = "ms"; } catch { /* private window */ }

export const language = () => lang;

export function t(key, values = {}) {
  const text = (lang === "ms" ? MS : EN)[key] ?? EN[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "");
}

/** Set fixed words on the page and call redraw when the language changes. */
export function languages(redraw) {
  const apply = () => {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.lang === lang));
  };
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => {
    lang = b.dataset.lang;
    try { localStorage.setItem("smartbin-lang", lang); } catch { /* private window */ }
    apply();
    redraw();
  }));
  apply();
}

export const wordLists = { EN, MS };

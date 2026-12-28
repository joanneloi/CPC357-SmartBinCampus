// Fill level against time: measured line, predicted line with its 80% window,
// collections, and a crosshair that reads the values.
import { clock, when } from "./common.js";

const BLUE = "#0b4ea2", INK = "#101820", GRID = "#e3e8ed";

export function timeChart(box, { readings = [], forecast = [], events = [], limit = 90, height = 220, words = {} }) {
  const label = { measured: "Measured", expected: "Expected", early: "earliest", late: "latest", limit: `${limit}% full`, ...words };
  const pts = readings.map(([a, v]) => [+new Date(a), v]);
  const next = forecast.map(([a, ...v]) => [+new Date(a), ...v]);
  const all = [...pts, ...next];
  box.innerHTML = "";
  if (all.length < 2) return;
  const W = Math.max(280, box.clientWidth || 340), H = height, L = 34, R = 8, T = 18, B = 24;
  const x0 = all[0][0], x1 = Math.max(all[all.length - 1][0], x0 + 60000);
  const x = (v) => L + (v - x0) / (x1 - x0) * (W - L - R);
  const y = (v) => T + (100 - v) / 100 * (H - T - B);

  let path = "", open = false;
  for (const [a, v] of pts) {
    if (v == null) { open = false; continue; }
    path += `${open ? "L" : "M"}${x(a).toFixed(1)} ${y(v).toFixed(1)}`;
    open = true;
  }
  const line = (k) => next.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[k]).toFixed(1)}`).join("");
  const wide = next.length && next[0].length > 2;
  const band = wide ? `${line(3)}${[...next].reverse().map((p) => `L${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("")}Z` : "";

  // about one time label for every 90 px, on round hours or minutes
  const steps = [5, 10, 15, 30, 60, 120, 180, 360, 720, 1440, 2880].map((m) => m * 60000);
  const step = steps.find((s) => (x1 - x0) / s <= W / 90) ?? 7 * 1440 * 60000;
  const shift = 8 * 3600000;                                   // Malaysian midnight
  const ticks = [];
  for (let v = Math.ceil((x0 + shift) / step) * step - shift; v <= x1; v += step) ticks.push(v);
  const name = (v) => step >= 86400000 ? new Date(v).toLocaleDateString("en-GB", { timeZone: "Asia/Kuala_Lumpur", day: "numeric", month: "short" })
    : step >= 6 * 3600000 && clock(v) === "00:00" ? new Date(v).toLocaleDateString("en-GB", { timeZone: "Asia/Kuala_Lumpur", weekday: "short", day: "numeric" }) : clock(v);

  box.classList.add("chart");
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${label.measured}, %">
    ${[0, 50, 100].map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${GRID}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}%</text>`).join("")}
    ${ticks.map((v) => `<text x="${x(v)}" y="${H - 6}" text-anchor="${x(v) > W - 26 ? "end" : x(v) < L + 14 ? "start" : "middle"}">${name(v)}</text>`).join("")}
    ${events.map((a) => +new Date(a)).filter((a) => a >= x0 && a <= x1).map((a) => `<line x1="${x(a)}" x2="${x(a)}" y1="${T}" y2="${H - B}" stroke="${INK}" stroke-width="1.5" stroke-dasharray="3 3"/>`).join("")}
    ${band ? `<path d="${band}" fill="${BLUE}" opacity=".18"/>` : ""}
    <line x1="${L}" x2="${W - R}" y1="${y(limit)}" y2="${y(limit)}" stroke="#525e6b" stroke-width="1.5" stroke-dasharray="6 4"/>
    <text x="${L + 2}" y="${y(limit) - 13}" dominant-baseline="hanging" style="paint-order:stroke;stroke:#fff;stroke-width:3px">${label.limit}</text>
    <path d="${path}" fill="none" stroke="${BLUE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${next.length ? `<path d="${line(wide ? 2 : 1)}" fill="none" stroke="${BLUE}" stroke-width="2" stroke-dasharray="5 4"/>` : ""}
    <g class="cross" visibility="hidden"><line y1="${T}" y2="${H - B}" stroke="${INK}"/><circle r="5" fill="${BLUE}" stroke="#fff" stroke-width="2"/></g>
    <rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/>
  </svg><div class="tip" hidden></div>`;

  const svg = box.querySelector("svg"), cross = box.querySelector(".cross"), tip = box.querySelector(".tip");
  const seen = [...pts.filter((p) => p[1] != null).map((p) => ({ a: p[0], v: p[1] })),
    ...next.map((p) => ({ a: p[0], v: wide ? p[2] : p[1], lo: p[1], hi: p[3], next: true }))];
  const show = (e) => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * W / r.width;
    const p = seen.reduce((m, q) => (Math.abs(x(q.a) - px) < Math.abs(x(m.a) - px) ? q : m));
    cross.setAttribute("visibility", "visible");
    cross.firstChild.setAttribute("x1", x(p.a)); cross.firstChild.setAttribute("x2", x(p.a));
    cross.lastChild.setAttribute("cx", x(p.a)); cross.lastChild.setAttribute("cy", y(p.v));
    tip.hidden = false;
    tip.innerHTML = `${when(p.a)}<br><b>${p.next ? label.expected : label.measured} ${Math.round(p.v)}%</b>${p.next && wide ? `<br>${Math.round(p.lo)}% to ${Math.round(p.hi)}%` : ""}`;
    tip.style.left = `${Math.min(r.width - 60, Math.max(60, x(p.a) * r.width / W))}px`;
    tip.style.top = `${y(p.v) * r.height / H - 10}px`;
  };
  const hide = () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; };
  svg.addEventListener("pointermove", show);
  svg.addEventListener("pointerdown", show);
  svg.addEventListener("pointerleave", hide);
}

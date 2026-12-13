// Renders a recorded game (a game_timelines row from backend/ingame_stats_bot.py) as the
// post-game SUMMARY and GOLD TIMELINE panels (artboards "Post-game analysis" / "Gold growth").
// Used by postgame.html (js/postgameDisplay.js) and review.html (js/review.js); styles in
// css/postgame.css. Positions are on a 1920x1080 stage. Pure DOM, no network, no storage.
//   teams = { blue: { name, logo }, red: { name, logo } }
// Each render returns false (and leaves `root` empty) when the row has no final snapshot.
import { summaryModel, finalLead, goldLines, linePath, objectiveRows, formatGold, formatClock, cropUrl } from "./playerStatsCore.js?v=7";
import { itemIcon } from "./iconManifest.js?v=1";
import { heroPick } from "./heroPickArt.js?v=1";

const SIDES = ["blue", "red"];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const teamName = (teams, side) => esc((teams?.[side]?.name || "").trim() || side);
const num = (v) => (typeof v === "number" ? v : "");

// Each slot: the recognised item's wiki icon, else the HUD crop, else empty.
function itemsHtml(items, names) {
  return (items || []).slice(0, 6).concat(Array(6).fill(null)).slice(0, 6)
    .map((crop, i) => itemIcon(names?.[i]) ?? cropUrl(crop))
    .map((url) => (url ? `<i class="filled" style="background-image:url('${url}')"></i>` : "<i></i>")).join("");
}

function playerHtml(p) {
  const kda = [p.k, p.d, p.a].every((v) => typeof v === "number") ? `${p.k}/${p.d}/${p.a}` : "";
  // a recognised hero: its draft art with the name; otherwise the HUD crop in a circle
  const pick = heroPick(p.hero);
  const portrait = cropUrl(p.portrait);
  const hero = pick
    ? `<img class="pg-hero-art" src="${pick.img}" alt=""><span class="pg-hero-name">${esc(pick.name)}</span>`
    : `<span class="pg-portrait"${portrait ? ` style="background-image:url('${portrait}')"` : ""}></span>`;
  return `<div class="pg-player">
    ${p.name ? `<div class="pg-name">${esc(p.name)}</div>` : ""}
    <div class="pg-hero${pick ? " art" : ""}">${hero}</div>
    <div class="pg-kda"><div class="pg-label">KDA</div><div class="pg-kda-v">${kda}</div></div>
    <div class="pg-earned"><div class="pg-label">GOLD EARNED</div><div class="pg-gold-v">${formatGold(p.gold)}</div>
      ${p.share == null ? "" : `<div class="pg-share">${p.share}% OF TEAM GOLD</div>`}</div>
    <div class="pg-items">${itemsHtml(p.items, p.itemNames)}</div>
  </div>`;
}

export function renderSummary(root, row, teams) {
  const m = summaryModel(row);
  root.innerHTML = "";
  if (!m) return false;
  const t = m.teams;
  const stat = (label, key, fmt = num) =>
    `<div class="pg-stat"><span class="pg-stat-blue">${fmt(t.blue[key])}</span><span class="pg-stat-label">${label}</span>`
    + `<span class="pg-stat-red">${fmt(t.red[key])}</span></div>`;
  root.innerHTML = `
    ${SIDES.map((side) => `<div class="pg-players ${side}">${m.players[side].map(playerHtml).join("")}</div>`).join("")}
    <div class="pg-center">
      <div class="pg-card pg-time"><div class="pg-card-head">GAME TIME</div><div class="pg-time-v">${formatClock(m.duration)}</div></div>
      ${stat("GOLD", "gold", formatGold)}${stat("KILLS", "kills")}${stat("TOWERS", "tower")}${stat("LORDS", "lord")}
      ${m.goldShare ? `<div class="pg-card pg-share-card"><div class="pg-label">SHARE OF ALL GOLD</div>
        <div class="pg-share-bar"><span class="blue" style="width:${m.goldShare.blue}%">${m.goldShare.blue}%</span>`
        + `<span class="red">${m.goldShare.red}%</span></div></div>` : ""}
    </div>`;
  return true;
}

// ---------- gold timeline ----------

const PLOT = { x: 60, y: 40, w: 960, h: 520 }; // inside the SVG's 1040x600 viewBox
const TOWER_SVG = '<svg viewBox="0 0 24 24" class="pg-obj-ic tower" aria-hidden="true"><path fill="currentColor" d="M5 2h3v2.5h2.2V2h3.6v2.5H16V2h3v6l-2.3 2.2.9 8.3H6.4l.9-8.3L5 8V2zm-.5 18h15v2.5h-15V20z"/></svg>';
const LORD_SVG = '<svg viewBox="0 0 24 24" class="pg-obj-ic lord" aria-hidden="true"><path fill="currentColor" d="M3 3l3.6 3L9 2.5l3 3.3 3-3.3L17.4 6 21 3v7.5c0 4.8-3.4 8.9-8 10.4V13.6c0-2.5 2-4.6 4.5-5.1-2.3-.2-4.4 1-5.5 2.9-1.1-1.9-3.2-3.1-5.5-2.9 2.5.5 4.5 2.6 4.5 5.1v7.3c-4.6-1.5-8-5.6-8-10.4V3z"/></svg>';

function graphSvg(row) {
  const lines = goldLines(row.samples);
  const all = [...lines.blue, ...lines.red];
  const top = Math.max(0, ...all.map(([, g]) => g));
  const maxGold = Math.max(10000, Math.ceil(top / 10000) * 10000);
  const maxClock = Math.max(60, row.duration_s || 0, ...all.map(([c]) => c));
  const dims = { width: PLOT.w, height: PLOT.h, maxClock, maxGold };
  const X = (c) => PLOT.x + (c / maxClock) * PLOT.w;
  const Y = (g) => PLOT.y + PLOT.h - (g / maxGold) * PLOT.h;
  const grid = [];
  for (let g = 10000; g <= maxGold; g += 10000) grid.push(`<line x1="${PLOT.x}" y1="${Y(g)}" x2="${PLOT.x + PLOT.w}" y2="${Y(g)}"/>`);
  const yLabels = [];
  for (let g = 0; g <= maxGold; g += 10000) yLabels.push(`<text x="50" y="${Y(g) + 5}">${g ? `${g / 1000}K` : "0"}</text>`);
  const xLabels = [];
  for (let c = 0; c <= maxClock; c += 180) xLabels.push(`<text x="${X(c)}" y="588">${formatClock(c).replace(/^0(?=\d:)/, "")}</text>`);
  const path = (pts) => linePath(pts, dims);
  const blueArea = lines.blue.length
    ? `<path class="pg-area" d="${path(lines.blue)} L${PLOT.w} ${PLOT.h} L0 ${PLOT.h} Z" transform="translate(${PLOT.x} ${PLOT.y})"/>` : "";
  const lineEl = (side) => (lines[side].length
    ? `<path class="pg-line ${side}" pathLength="1" d="${path(lines[side])}" transform="translate(${PLOT.x} ${PLOT.y})"/>` : "");
  const lords = (row.events || []).filter((e) => e.kind === "lord" && typeof e.teamGold === "number")
    .map((e) => `<circle class="pg-lord-dot" cx="${X(e.clock)}" cy="${Y(e.teamGold)}" r="8"/>`).join("");
  // end dots and final values: the higher line's label above its dot, the lower one's below
  const ends = SIDES.map((side) => lines[side].at(-1)).map((p, i) => p && { side: SIDES[i], c: p[0], g: p[1] }).filter(Boolean);
  const hi = ends.length ? Math.max(...ends.map((e) => e.g)) : 0;
  const endEls = ends.map((e) => `<circle class="pg-end ${e.side}" cx="${X(e.c)}" cy="${Y(e.g)}" r="7"/>`
    + `<text class="pg-end-v ${e.side}" x="${X(e.c) - 16}" y="${e.g === hi ? Y(e.g) - 12 : Y(e.g) + 30}">${formatGold(e.g)}</text>`).join("");
  return `<svg class="pg-graph" width="1020" height="640" viewBox="0 0 1040 600" role="img" aria-label="Team gold over game time">
    <g class="pg-grid">${grid.join("")}</g>
    <line class="pg-axis" x1="${PLOT.x}" y1="${PLOT.y + PLOT.h}" x2="${PLOT.x + PLOT.w}" y2="${PLOT.y + PLOT.h}"/>
    <g class="pg-ylabels">${yLabels.join("")}</g><g class="pg-xlabels">${xLabels.join("")}</g>
    ${blueArea}${lineEl("red")}${lineEl("blue")}<g>${lords}</g>${endEls}
  </svg>`;
}

const OBJ_ROWS = 10; // what fits above the sponsor card

export function renderTimeline(root, row, teams) {
  root.innerHTML = "";
  if (!row?.final) return false;
  const lead = finalLead(row.final.teams);
  root.innerHTML = `
    <div class="pg-card pg-graph-card">
      <div class="pg-graph-head"><span class="pg-graph-title">TEAM GOLD OVER GAME TIME</span>
        <span class="pg-legend"><span class="blue"><i></i>${teamName(teams, "blue")}</span><span class="red"><i></i>${teamName(teams, "red")}</span></span></div>
      ${graphSvg(row)}
    </div>
    <div class="pg-objectives">${SIDES.map((side) => `<div class="pg-card pg-obj ${side}">
      <div class="pg-obj-head">${teamName(teams, side)}</div>
      <div class="pg-obj-cols"><span>OBJ</span><span>TIME</span><span>TEAM GOLD</span></div>
      ${objectiveRows(row.events, side).slice(0, OBJ_ROWS).map((r) => `<div class="pg-obj-row">
        ${r.kind === "lord" ? LORD_SVG : TOWER_SVG}<span>${formatClock(r.clock)}</span><span class="pg-obj-gold">${formatGold(r.teamGold)}</span></div>`).join("")}
    </div>`).join("")}</div>
    ${lead ? `<div class="pg-lead"><span class="pg-lead-label">FINAL GOLD LEAD</span>`
      + `<span class="pg-lead-v ${lead.side}">${teamName(teams, lead.side)} +${formatGold(lead.diff)}</span></div>` : ""}`;
  return true;
}

// The intro wipe of the gold lines (stroke-dashoffset), for the page to call when the view appears.
export function drawLines(root) {
  root.querySelectorAll(".pg-line").forEach((el, i) => {
    el.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }],
      { duration: 1400, delay: 200 + i * 150, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "both" });
  });
}

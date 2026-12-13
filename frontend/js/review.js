// review.html: browse the games recorded by backend/ingame_stats_bot.py (Supabase game_timelines),
// render one with the post-game panels (js/postgameRender.js) and download its JSON / CSV.
// A normal page, not an overlay: errors are shown as text here.
import * as api from "./heroStatsApi.js?v=5";
import { renderSummary, renderTimeline, drawLines } from "./postgameRender.js?v=6";
import { formatClock, timelineCsv } from "./playerStatsCore.js?v=5";

const $ = (id) => document.getElementById(id);
let current = null;
let listRun = 0; // a quick tournament switch must not append an older answer to the newer list

// the 1920-wide stages follow the column width
const fit = () => document.querySelectorAll(".rv-frame").forEach((f) => {
  f.querySelector(".pg-stage").style.transform = `scale(${f.clientWidth / 1920})`;
});
new ResizeObserver(fit).observe($("summary-frame").parentElement);

const when = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");
const teamsOf = (g) => ({ blue: { name: g?.blue_team || "" }, red: { name: g?.red_team || "" } });
const label = (g) => (g?.blue_team || g?.red_team ? `${g.blue_team || "BLUE"} vs ${g.red_team || "RED"}` : "Not linked to a logged game");

function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function openGame(id, button) {
  document.querySelectorAll(".rv-games button").forEach((b) => b.setAttribute("aria-current", String(b === button)));
  $("game-status").textContent = "Loading…";
  try {
    current = await api.getTimeline(id);
  } catch (e) {
    current = null;
    $("game-status").textContent = `Couldn't load this game: ${e.message}`;
    return;
  }
  const g = current?.games;
  $("game-title").textContent = `${label(g)} · ${when(current?.started_at)}`;
  const teams = teamsOf(g);
  const shown = !!current && renderSummary($("summary"), current, teams) && renderTimeline($("timeline"), current, teams);
  $("summary-frame").hidden = $("timeline-frame").hidden = !shown;
  $("download-json").hidden = $("download-csv").hidden = !current;
  $("game-status").textContent = shown ? "" : "No final snapshot (the game is live, or the bot stopped before it ended).";
  fit();
  if (shown) drawLines($("timeline"));
}

async function loadGames(tournamentId) {
  const run = ++listRun;
  $("games").innerHTML = "";
  $("list-status").textContent = "Loading…";
  let rows;
  try {
    rows = await api.listTimelines(tournamentId);
  } catch (e) {
    if (run !== listRun) return;
    $("list-status").textContent = `Couldn't load games: ${e.message}`;
    return;
  }
  if (run !== listRun) return;
  $("list-status").textContent = rows.length ? "" : "No recorded games yet.";
  for (const r of rows) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.innerHTML = '<span class="rv-teams"></span><span class="rv-meta"></span>';
    b.querySelector(".rv-teams").textContent = label(r.games);
    const meta = b.querySelector(".rv-meta");
    meta.textContent = `${when(r.started_at)} · ${r.duration_s != null ? formatClock(r.duration_s) : "--:--"}`;
    for (const tag of [r.partial && "PARTIAL", r.status === "live" && "LIVE"].filter(Boolean)) {
      const t = document.createElement("span");
      t.className = "rv-tag";
      t.textContent = tag;
      meta.append(t);
    }
    b.addEventListener("click", () => openGame(r.id, b));
    li.append(b);
    $("games").append(li);
  }
}

async function init() {
  try {
    const [tournaments, active] = await Promise.all([api.listTournaments(), api.getActiveTournamentId()]);
    for (const t of tournaments) $("tournament").add(new Option(t.name, t.id, false, t.id === active));
    if (tournaments.length) loadGames($("tournament").value);
    else $("list-status").textContent = "No tournaments yet (create one in the controller's TOURNAMENT STATS panel).";
  } catch (e) {
    $("list-status").textContent = `Couldn't reach the stats database: ${e.message}`;
  }
}

$("tournament").addEventListener("change", () => loadGames($("tournament").value));
$("download-json").addEventListener("click", () => {
  if (current) download(`game_${current.id.slice(0, 8)}.json`, JSON.stringify(current, null, 2), "application/json");
});
$("download-csv").addEventListener("click", () => {
  if (current) download(`game_${current.id.slice(0, 8)}.csv`, timelineCsv(current.samples), "text/csv");
});
init();

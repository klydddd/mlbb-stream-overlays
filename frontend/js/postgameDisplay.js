// postgameDisplay.js — drives postgame.html (POST-GAME SUMMARY / GOLD TIMELINE).
// The view comes from the URL hash (#summary | #timeline), set by js/overlayChain.js from the
// switch message. A switch between the two views swaps it in place (no reload); any other
// switch plays the outro and leaves (draft source only), like pause.html.
// Data: the newest final game_timelines row of the active tournament, fetched on load and on
// {type: "tournament-stats-changed"}. The post-match check page can preview a test read over it
// ({type: "postgame-preview"}, js/postgamePreview.js), never saved. If Supabase fails or the game has no final snapshot the
// panels stay hidden: no error text on the overlay.
import { onMessage, onOpen, send } from "./websocketClient.js?v=2";
import { followSwitch } from "./overlayChain.js?v=4";
import { mountStateMirror } from "./stateMirror.js?v=4";
import { mountSponsorSlideshow } from "./sponsorSlideshow.js?v=6";
import { watchSeriesRace, DEFAULT_RACE } from "./seriesRace.js?v=3";
import * as api from "./heroStatsApi.js?v=5";
import { renderSummary, renderTimeline, drawLines } from "./postgameRender.js?v=9";
import { MOCK_TIMELINE } from "./mockPostgame.js?v=1";
import { withPreview } from "./postgamePreview.js?v=3";

// keep this page's storage current with what arrives live (js/stateMirror.js)
mountStateMirror();

const $ = (id) => document.getElementById(id);
const stage = $("stage");
const VIEW_FOR = { "show-postgame-summary": "summary", "show-postgame-timeline": "timeline" };
const TITLES = { summary: "POST-GAME", timeline: "POST-GAME · GOLD GROWTH" };
const SIDES = ["blue", "red"];
const EASE_IN = "cubic-bezier(0.4, 0, 1, 1)";
const EASE_OUT = "cubic-bezier(0.2, 0.8, 0.2, 1)";

function fitStage() {
  const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
  stage.style.transform = `scale(${scale})`;
}
window.addEventListener("resize", fitStage);
fitStage();

let view = TITLES[location.hash.slice(1)] ? location.hash.slice(1) : "summary";
let row = null;
// the check page's "Send to summary" read, drawn over row until cleared, a reload or the next load() (memory only)
let preview = null;
let previewAt = null;
let race = DEFAULT_RACE;
const ls = (k) => localStorage.getItem(k);
const params = new URLSearchParams(location.search);
const FORCE_MOCK = params.get("mock") === "1";
const DEMO_ROOM = params.get("room") === "demo";

function storedTeams() {
  return Object.fromEntries(SIDES.map((s) => [s, { name: (ls(`${s}-team-name`) || "").trim(), logo: ls(`logo-${s}`) }]));
}

// long names shrink to fit the plate
function fitName(el) {
  el.style.fontSize = "";
  const room = el.parentElement.clientWidth - 60;
  for (let px = 64; px > 28 && el.scrollWidth > room; px -= 2) el.style.fontSize = `${px}px`;
}

function renderHeader() {
  const teams = storedTeams();
  const winner = row?.games?.winner;
  for (const side of SIDES) {
    const name = $(`${side}-name`);
    name.textContent = teams[side].name || side;
    fitName(name);
    const logo = $(`${side}-logo`);
    if (teams[side].logo) logo.src = teams[side].logo;
    logo.hidden = !teams[side].logo;
    const score = Math.max(0, parseInt(ls(`${side}-score`), 10) || 0);
    $(`${side}-pips`).innerHTML = Array.from({ length: race }, (_, i) => `<i${i < score ? ' class="won"' : ""}></i>`).join("");
    const chip = $(`${side}-result`);
    chip.hidden = winner !== "blue" && winner !== "red";
    chip.textContent = winner === side ? "VICTORY" : "DEFEAT";
    chip.classList.toggle("win", winner === side);
  }
  const round = (ls("round-name") || "").trim();
  const game = (ls("game-number") || "").trim();
  $("ribbon-game").textContent = [round, game && `GAME ${game}`].filter(Boolean).join(" · ");
  $("ribbon-title").textContent = TITLES[view];
}

function renderData() {
  const teams = storedTeams();
  renderSummary($("summary-data"), withPreview(row, preview?.players, preview?.duration), teams);
  renderTimeline($("timeline-data"), row, teams);
}

function showView() {
  $("view-summary").hidden = view !== "summary";
  $("view-timeline").hidden = view !== "timeline";
  $("ribbon-title").textContent = TITLES[view];
  if (view === "timeline") drawLines($("timeline-data"));
}

async function load() {
  preview = null; // new data (e.g. the next game): the real read again
  if (FORCE_MOCK) {
    row = MOCK_TIMELINE;
  } else {
    try {
      const id = await api.getActiveTournamentId();
      const next = id ? await api.latestTimeline(id) : null;
      row = next || (DEMO_ROOM ? MOCK_TIMELINE : null);
    } catch (e) {
      console.warn("[postgame] can't load the game timeline", e); // keep what's shown
      if (!row && DEMO_ROOM) row = MOCK_TIMELINE;
    }
  }
  renderHeader();
  renderData();
  if (view === "timeline") drawLines($("timeline-data"));
}

// chain: the shown view's player rows and cards rise in one after another, top to bottom
// (opacity is fine here: this page is opaque)
function chain() {
  const els = [...$(`view-${view}`).querySelectorAll(".pg-player, .pg-card, .pg-lead")]
    .filter((el) => el.offsetParent)
    .map((el) => ({ el, r: el.getBoundingClientRect() }))
    .sort((a, b) => a.r.top - b.r.top || a.r.left - b.r.left);
  els.forEach(({ el }, i) => el.animate(
    [{ transform: "translateY(28px)", opacity: 0 }, { transform: "none", opacity: 1 }],
    { duration: 380, delay: 150 + i * 55, easing: EASE_OUT, fill: "backwards" }));
}

// swap #summary <-> #timeline in place: the new view wipes in from the left, then chains
function setView(next) {
  if (next === view) return;
  view = next;
  history.replaceState(null, "", "#" + view); // a reload keeps the view
  showView();
  $(`view-${view}`).animate([{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }],
    { duration: 500, easing: EASE_OUT });
  chain();
}

// intro: the stage wipes open from the middle; outro: it wipes shut (no opacity)
function intro() {
  stage.animate([{ clipPath: "inset(0 50% 0 50%)" }, { clipPath: "inset(0 0 0 0)" }], { duration: 600, easing: EASE_OUT });
}

let leaving = false;
function playOutro(done) {
  if (leaving) return; // the same message arrives over BroadcastChannel and WebSocket
  leaving = true;
  stage.animate([{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 50% 0 50%)" }],
    { duration: 450, easing: EASE_IN, fill: "forwards" }).finished.then(() => setTimeout(done, 60));
}

function handleMessage(data) {
  const next = VIEW_FOR[data?.type];
  if (next) return setView(next);
  if (followSwitch(data?.type, "postgame.html", playOutro)) return;
  if (data?.type === "postgame-preview") {
    if (data.at === previewAt) return; // the same message arrives over BroadcastChannel and WebSocket
    previewAt = data.at;
    preview = data.players ? { players: data.players, duration: data.duration } : null;
    return renderData();
  }
  if (data?.type === "tournament-stats-changed") load(); // e.g. +1 just linked this game (VICTORY / DEFEAT)
}

watchSeriesRace((value) => {
  race = value;
  renderHeader();
});
mountSponsorSlideshow($("summary-sponsors"));
mountSponsorSlideshow($("timeline-sponsors"));
renderHeader();
showView();
intro();
load().then(chain); // the rows exist once the first data is in
document.fonts.ready.then(renderHeader); // re-fit names once Anton has loaded

const channel = new BroadcastChannel("team_channel");
channel.addEventListener("message", (e) => handleMessage(e.data));
onMessage(handleMessage);
// a page loaded after "Send to summary" (SHOW SUMMARY, a refresh) asks the check page for its preview
channel.postMessage({ type: "postgame-preview-request" });
onOpen(() => send({ type: "postgame-preview-request" }));
window.addEventListener("storage", renderHeader);

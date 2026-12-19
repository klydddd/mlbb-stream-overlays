// In-game overlay (gameDisplay.html). Listens on all three sync channels:
// localStorage (restore on load + `storage` events), BroadcastChannel "team_channel",
// and the WebSocket room. Control side lives in js/ingame.js + js/control.js.
import { onMessage } from "./websocketClient.js?v=2";
import { followSwitch } from "./overlayChain.js?v=4";
import { mountSponsorSlideshow } from "./sponsorSlideshow.js?v=6";
import { watchSeriesRace, DEFAULT_RACE } from "./seriesRace.js?v=3";
import { mountStateMirror } from "./stateMirror.js?v=4";
import { mountGoldBoard } from "./goldBoard.js?v=9";
import { mountItemCheck } from "./itemCheck.js?v=13";

// keep this page's storage current with what arrives live (js/stateMirror.js)
mountStateMirror();

// The in-game HUD source is the draft chain's host: the SHOW <page> buttons move this tab
// (js/overlayChain.js), even when OBS loaded gameDisplay.html directly.
try { sessionStorage.setItem("overlay-chain", "1"); } catch { /* ignore */ }
import {
  anim, playIntro, playOutro, wipeSwap, revealPanel, concealPanel, swapIcon, scoreChanged, playSwitch,
} from "./gameDisplayAnim.js?v=7";

// pips per team: race to 1/2/3 from the controller (js/seriesRace.js)
let MAX_WINS = DEFAULT_RACE;
const MAP_LABELS = {
  "healing-turtle": "HEALING TURTLE",
  "revealing-wisps": "REVEALING WISPS",
  "golden-turret": "GOLDEN TURRET",
  "flying-cloud": "FLYING CLOUD",
};

const $ = (id) => document.getElementById(id);

// ---------- Fit the 1920x1080 stage to the window ----------

function fitStage() {
  const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
  $("stage").style.transform = `scale(${scale})`;
}
window.addEventListener("resize", fitStage);
fitStage();

// ---------- Animated updates ----------
// Before `ready` (restoring from localStorage on load) values are applied directly;
// the intro animates them in. After that, changes animate (js/gameDisplayAnim.js).
let ready = false;
let switching = false;

// Team names and casters arrive on every keystroke, so text changes are debounced
// and serialized per key: one animation runs once typing pauses, and only the
// latest value is shown.
const TYPING_PAUSE_MS = 350;
const pending = {};
const timers = {};
const busy = {};

function queue(key, task, delay = TYPING_PAUSE_MS) {
  pending[key] = task;
  clearTimeout(timers[key]);
  timers[key] = setTimeout(() => drain(key), delay);
}

async function drain(key) {
  if (busy[key] || !pending[key]) return; // a running task re-drains when it ends
  const task = pending[key];
  pending[key] = null;
  busy[key] = true;
  try {
    await task();
  } finally {
    busy[key] = false;
  }
  if (pending[key]) drain(key);
}

// ---------- Setters ----------

// Team names must always show in full on one line in the space before the pips.
// First squeeze horizontally (design default 82%, down to 70%), then shrink the font.
const NAME_FONT = "{px}px Anton";
const NAME_FONT_PX = 39;
const NAME_SPACE_PX = 104; // plate padding to the first pip
const NAME_SQUEEZE = 0.82;
const NAME_SQUEEZE_MIN = 0.7;
const NAME_TRACKING = 0; // letter-spacing in em, not included in measureText
const measureCtx = document.createElement("canvas").getContext("2d");

function fitName(el) {
  measureCtx.font = NAME_FONT.replace("{px}", NAME_FONT_PX);
  const natural = measureCtx.measureText(el.textContent).width + el.textContent.length * NAME_TRACKING * NAME_FONT_PX;
  let squeeze = NAME_SQUEEZE;
  let fontPx = NAME_FONT_PX;
  if (natural * squeeze > NAME_SPACE_PX) {
    squeeze = Math.max(NAME_SQUEEZE_MIN, NAME_SPACE_PX / natural);
    if (natural * squeeze > NAME_SPACE_PX) fontPx = NAME_FONT_PX * NAME_SPACE_PX / (natural * squeeze);
  }
  el.style.transform = `scaleX(${squeeze})`;
  el.style.fontSize = `${fontPx}px`;
}

const wantedName = { blue: "TEAM", red: "TEAM" };

function applyName(side) {
  const el = $(`${side}-name`);
  el.textContent = wantedName[side];
  fitName(el);
  // cam frame chip: the real name only, not the "TEAM" placeholder
  $(`${side}-cam-tag`).textContent = wantedName[side] === "TEAM" ? "" : wantedName[side];
}

function setTeamName(side, name) {
  wantedName[side] = (name || "").trim() || "TEAM";
  if (!ready) return applyName(side);
  if (switching) return; // the switch animation applies the latest names
  queue(`${side}-name`, async () => {
    if ($(`${side}-name`).textContent === wantedName[side]) return;
    await wipeSwap($(`${side}-name`), side === "blue" ? "left" : "right", () => applyName(side));
  });
}

// SWITCH TEAMS: plates fold in, names change, plates unfold
async function switchTeams(blueName, redName) {
  if (blueName !== undefined) wantedName.blue = (blueName || "").trim() || "TEAM";
  if (redName !== undefined) wantedName.red = (redName || "").trim() || "TEAM";
  if (!ready) {
    applyName("blue");
    applyName("red");
    return;
  }
  if (switching) return; // same message via BroadcastChannel + WebSocket
  switching = true;
  ["blue", "red"].forEach((side) => {
    clearTimeout(timers[`${side}-name`]);
    pending[`${side}-name`] = null;
  });
  try {
    await playSwitch(() => {
      applyName("blue");
      applyName("red");
    });
  } finally {
    switching = false;
  }
  // a name that changed again while switching animates normally
  ["blue", "red"].forEach((side) => {
    if ($(`${side}-name`).textContent !== wantedName[side]) setTeamName(side, wantedName[side]);
  });
}

// re-fit once Anton has loaded (measurements before that use the fallback font)
document.fonts.load(NAME_FONT.replace("{px}", NAME_FONT_PX)).then(() => {
  fitName($("blue-name"));
  fitName($("red-name"));
});

// Series score (games won, from the controller) lights the pips (MAX_WINS of them). The big number
// beside it shows this game's kills instead (from the stats bot, see setKills).
const shownScore = { blue: 0, red: 0 };

function setScore(side, value) {
  const score = Math.max(0, parseInt(value, 10) || 0);
  const prev = shownScore[side];
  shownScore[side] = score;
  const pips = [...$(`${side}-pips`).children];
  // fill outward from the team name: blue left-to-right, red right-to-left
  if (side === "red") pips.reverse();
  pips.forEach((pip, i) => {
    pip.hidden = i >= MAX_WINS;
    pip.classList.toggle("won", i < Math.min(score, MAX_WINS));
  });

  // the same update can arrive several times (BroadcastChannel, WebSocket, storage)
  if (!ready || score === prev) return;
  const newPips = score > prev ? pips.slice(Math.min(prev, MAX_WINS), Math.min(score, MAX_WINS)) : [];
  scoreChanged(null, newPips, score > prev);
}

// Kills this game, from backend/ingame_stats_bot.py, in the big number by the timer.
const shownKills = { blue: 0, red: 0 };

function setKills(side, value) {
  const kills = Math.max(0, parseInt(value, 10) || 0);
  const prev = shownKills[side];
  shownKills[side] = kills;
  $(`${side}-score`).textContent = kills;
  // the bot resends every few seconds; only animate a real change
  if (ready && kills !== prev) scoreChanged($(`${side}-score`), [], kills > prev);
}

function applyCasters(value) {
  $("casters-text").textContent = value;
  $("casters-bar").hidden = !value;
}

function applyMapType(slug) {
  const label = MAP_LABELS[slug] || "";
  $("map-type-text").textContent = label;
  $("map-type-panel").hidden = !label;
  // icon file per map, e.g. Assets/gameProper/maps/flying-cloud.png (img hides itself if missing)
  const img = $("map-type-img");
  img.hidden = true;
  if (label) img.src = `Assets/gameProper/maps/${slug}.png`;
  else img.removeAttribute("src");
}

// A panel (casters bar / map panel): slides in when it gets a value, slides out
// when cleared, and swaps its content in place when the value changes.
async function updatePanel(panel, hasValue, isSame, apply, swapContent) {
  if (hasValue && panel.hidden) {
    apply();
    await revealPanel(panel);
  } else if (!hasValue && !panel.hidden) {
    const a = await concealPanel(panel);
    apply();
    a?.cancel();
  } else if (hasValue && !isSame()) {
    await swapContent();
  }
}

function setCasters(text) {
  const value = (text || "").trim();
  if (!ready) return applyCasters(value);
  queue("casters", () => updatePanel(
    $("casters-bar"),
    !!value,
    () => $("casters-text").textContent === value,
    () => applyCasters(value),
    () => wipeSwap($("casters-text"), "left", () => applyCasters(value)),
  ));
}

function setMapType(slug) {
  const label = MAP_LABELS[slug] || "";
  if (!ready) return applyMapType(slug);
  // a dropdown, not typing: no need to wait
  queue("map-type", () => updatePanel(
    $("map-type-panel"),
    !!label,
    () => $("map-type-text").textContent === label,
    () => applyMapType(slug),
    async () => {
      let applied = false;
      const applyOnce = () => { if (!applied) { applied = true; applyMapType(slug); } };
      await Promise.all([
        wipeSwap($("map-type-text"), "left", applyOnce),
        swapIcon(document.querySelector(".map-type-icon"), applyOnce),
      ]);
    },
  ), 0);
}

// Turtle / lord / tower / gold counts from backend/ingame_stats_bot.py (WebSocket only,
// not stored: the bot resends everything every few seconds, so a reload catches up).
function formatStat(stat, value) {
  if (value === null || value === undefined || value === "") return "";
  const n = Math.max(0, Number(value) || 0);
  if (stat === "gold" && n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

function setStats(stats) {
  ["blue", "red"].forEach((side) => {
    const values = stats?.[side];
    if (!values) return;
    Object.entries(values).forEach(([stat, value]) => {
      if (stat === "kills") return setKills(side, value);
      const el = document.querySelector(`.sb-side.${side} .sb-stats [data-stat="${stat}"]`);
      if (el) el.textContent = formatStat(stat, value);
    });
  });
}

function clearStats() {
  document.querySelectorAll(".sb-stats [data-stat]").forEach((el) => { el.textContent = ""; });
  setKills("blue", 0);
  setKills("red", 0);
}

// ---------- Player cam frames (INGAME > CAMS > CAM FRAMES, js/ingame.js) ----------
// localStorage cam-frames ("on" | missing = off) and cam-frame-size (cam width px, missing = 480),
// messages {type: "cam-frames" | "cam-frame-size", value}. Event setup: RESET DRAFT keeps them.

function setCamFrames(value) {
  $("stage").classList.toggle("show-cams", value === "on");
}

function setCamFrameSize(value) {
  const w = Math.min(640, Math.max(320, Number(value) || 480));
  $("stage").style.setProperty("--cam-w", `${w}px`);
  itemCheck.setCamWidth(w);
}

// ITEM CHECK (js/itemCheck.js): players' KDA, gold and items between the cam frames, 10 s per press.
const itemCheck = mountItemCheck($("item-check"));

// ---------- Team logos ----------
// Uploaded on the controller (js/showLogo.js) as Base64 data: localStorage logo-blue /
// logo-red, plus {type: "logo-update", team, data} and {type: "clear-logos"} messages.
// SWITCH TEAMS swaps them by sending two logo-update messages.

function setLogo(side, data) {
  const img = $(`${side}-logo`);
  if (data) img.src = data;
  else img.removeAttribute("src");
  img.hidden = !data;
  goldBoard.setLogo(side, data);
}

function resetAll() {
  clearStats();
  setLogo("blue", null);
  setLogo("red", null);
  setTeamName("blue", "");
  setTeamName("red", "");
  setScore("blue", 0);
  setScore("red", 0);
  setMapType(""); // casters are event setup: RESET DRAFT keeps them
}

// ---------- Restore from localStorage ----------

function loadFromStorage() {
  const ls = (k) => localStorage.getItem(k);
  setTeamName("blue", ls("blue-team-name"));
  setTeamName("red", ls("red-team-name"));
  setScore("blue", ls("blue-score"));
  setScore("red", ls("red-score"));
  setCasters(ls("casters"));
  setMapType(ls("map-type"));
  setLogo("blue", ls("logo-blue"));
  setLogo("red", ls("logo-red"));
  setCamFrames(ls("cam-frames"));
  setCamFrameSize(ls("cam-frame-size"));
}

// ---------- TURTLE / LORD spawn card ----------
// Slides in from the right, plays the monster webm once, slides out when it ends.
// The background (spawn-bg.webm, shared, src in gameDisplay.html) loops behind it.
// A newer press restarts it; spawnRun stops a stale `ended` from hiding the new card.
const spawnCard = $("spawn-card");
const spawnBg = $("spawn-bg");
const spawnArts = [...document.querySelectorAll(".spawn-art")]; // one preloaded video per monster
let spawnRun = 0;
let spawnShown = false;
let spawnAnim = null;
let spawnTimer = null;

function slideSpawn(from, to, easing, delay = 0) {
  spawnAnim?.cancel();
  spawnAnim = anim(spawnCard, [{ translate: from }, { translate: to }], { duration: 500, easing, delay });
  return spawnAnim.finished;
}

// Each text line rises out of / sinks into a slot at its own bottom edge: the clip keeps
// the visible part's bottom fixed while the line moves (no opacity, see gameDisplayAnim.js).
const LINE_DOWN = { translate: "0 100%", clipPath: "inset(0 0 100% 0)" };
const LINE_UP = { translate: "0 0", clipPath: "inset(0 0 0 0)" };
const spawnLines = () => [...$("spawn-text").children];

function hideSpawn(run) {
  if (run !== spawnRun || !spawnShown) return;
  clearTimeout(spawnTimer);
  spawnShown = false;
  // text sinks back into its slot (SPAWNED first), then the card slides out
  spawnLines().reverse().forEach((line, i) => {
    anim(line, [LINE_UP, LINE_DOWN], { duration: 260, delay: i * 70, easing: "cubic-bezier(0.55, 0, 0.75, 0.2)" });
  });
  slideSpawn("0 0", "100% 0", "cubic-bezier(0.55, 0, 0.75, 0.2)", 280).then(() => {
    if (run !== spawnRun) return;
    spawnCard.hidden = true;
    spawnBg.pause();
    spawnArts.forEach((v) => v.pause());
  }, () => {}); // cancelled by a newer press
}

function showSpawn(kind) {
  goldBoard.hide(); // same spot on screen
  const run = ++spawnRun;
  clearTimeout(spawnTimer);
  const art = spawnArts.find((v) => v.dataset.kind === kind);
  spawnArts.forEach((v) => {
    v.hidden = v !== art;
    if (v !== art) v.pause();
  });
  art.currentTime = 0;
  $("spawn-text").replaceChildren(...[kind.toUpperCase(), "SPAWNED"].map((t) => {
    const line = document.createElement("span");
    line.textContent = t;
    return line;
  }));
  spawnCard.dataset.kind = kind; // per-monster framing in css/gameDisplay.css
  art.onended = () => hideSpawn(run);
  spawnCard.hidden = false;
  // start the 30 s bg from 0 on each entrance: one showing (monster <= 8.4 s) never reaches its loop jump
  if (!spawnShown) spawnBg.currentTime = 0;
  spawnBg.play().catch(() => {});
  // missing/broken video (play() rejects): still show the text card for a while
  art.play().catch(() => {
    if (run === spawnRun) spawnTimer = setTimeout(() => hideSpawn(run), 6000);
  });
  if (!spawnShown) slideSpawn("100% 0", "0 0").catch(() => {});
  spawnShown = true;
  // inside the slide: the monster rises from the bottom with a slight overshoot,
  // then the two text lines rise out of their slots one after the other
  anim(art, [{ translate: "0 70px", scale: "0.88" }, { translate: "0 0", scale: "1" }],
    { duration: 750, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)" });
  spawnLines().forEach((line, i) => {
    anim(line, [LINE_DOWN, LINE_UP], { duration: 450, delay: 320 + i * 110 });
  });
}

// ---------- GOLD BOARD (js/goldBoard.js) ----------
// Players' gold from backend/ingame_stats_bot.py ({type: "ingame-players"}, WebSocket only);
// shown for 10 s by the GOLD BOARD button. It and the spawn card replace each other.
const goldBoard = mountGoldBoard($("gold-board"), { onShow: () => hideSpawn(spawnRun) });

// ---------- Messages (BroadcastChannel + WebSocket) ----------

// Out transition before the page switch; once only (the message comes over both
// BroadcastChannel and WebSocket), and no intro replays while leaving.
let leaving = false;
let lastEventAt = null;
function leaveWithOutro(go) {
  if (leaving) return;
  leaving = true;
  playOutro().then(go);
}

function handleMessage(data) {
  if (!data || typeof data !== "object") return;
  // SHOW DRAFT / HEROES / CAMS (js/overlayChain.js). The outro plays first.
  if (followSwitch(data.type, "gameDisplay.html", leaveWithOutro)) return;

  switch (data.type) {
    case "reset":
      resetAll();
      return;
    case "switch":
      switchTeams(data.blueTeamName, data.redTeamName);
      return;
    case "score-update":
      if (data.team === "blue" || data.team === "red") setScore(data.team, data.value);
      return;
    case "clear-scores":
      setScore("blue", 0);
      setScore("red", 0);
      return;
    case "casters":
      setCasters(data.value);
      return;
    case "map-type":
      setMapType(data.value);
      return;
    case "ingame-stats":
      setStats(data.stats);
      goldBoard.setTotals(data.stats);
      itemCheck.setTotals(data.stats);
      return;
    case "ingame-players":
      goldBoard.update(data);
      itemCheck.update(data);
      return;
    case "cam-frames":
      setCamFrames(data.value);
      return;
    case "ingame-event":
      if (data.at === lastEventAt) return; // same press arrives over BroadcastChannel and WebSocket
      lastEventAt = data.at;
      if (data.event === "turtle" || data.event === "lord") showSpawn(data.event);
      if (data.event === "gold-board") goldBoard.show();
      if (data.event === "item-check") itemCheck.show();
      return;
    case "cam-frame-size":
      setCamFrameSize(data.value);
      return;
    case "logo-update":
      if (data.team === "blue" || data.team === "red") setLogo(data.team, data.data);
      return;
    case "clear-logos":
      setLogo("blue", null);
      setLogo("red", null);
      return;
  }

  // older untyped messages from control.js
  if (data.blueTeamName !== undefined) setTeamName("blue", data.blueTeamName);
  if (data.redTeamName !== undefined) setTeamName("red", data.redTeamName);
}

// ---------- Storage events (controller in another tab of this browser) ----------

function handleStorage(e) {
  if (e.key === null) return resetAll(); // localStorage.clear() from RESET DRAFT
  const v = e.newValue;
  switch (e.key) {
    case "blue-team-name": return setTeamName("blue", v);
    case "red-team-name": return setTeamName("red", v);
    case "blue-score": return setScore("blue", v);
    case "red-score": return setScore("red", v);
    case "casters": return setCasters(v);
    case "map-type": return setMapType(v);
    case "logo-blue": return setLogo("blue", v);
    case "logo-red": return setLogo("red", v);
    case "cam-frames": return setCamFrames(v);
    case "cam-frame-size": return setCamFrameSize(v);
  }
}

loadFromStorage();
watchSeriesRace((value) => {
  MAX_WINS = value;
  // redraw without the "new pip" animation (setScore skips it when the score is unchanged)
  setScore("blue", shownScore.blue);
  setScore("red", shownScore.red);
});
mountSponsorSlideshow($("sponsors")); // handles its own storage/messages
// ---------- Game clock (the 00:00 above the league logo) ----------
// Counts up MM:SS from 00:00, starting when the intro animation has finished.
// Every intro (page load or OBS scene switch) resets it to 00:00 and starts again.
// Time is computed from a start timestamp, so it stays right even if the browser
// throttles timers while the source is off screen.
let clockStart = null;
let clockTimer = null;

function renderClock() {
  const secs = clockStart === null ? 0 : Math.max(0, Math.floor((Date.now() - clockStart) / 1000));
  const mm = String(Math.floor(secs / 60)).padStart(2, "0");
  const ss = String(secs % 60).padStart(2, "0");
  const text = `${mm}:${ss}`;
  const el = document.querySelector(".sb-timer");
  if (el.textContent !== text) el.textContent = text; // ticks 4x/s, changes once a second
}

function resetClock() {
  clearInterval(clockTimer);
  clockTimer = null;
  clockStart = null;
  renderClock();
}

function startClock() {
  clearInterval(clockTimer);
  clockStart = Date.now();
  renderClock();
  clockTimer = setInterval(renderClock, 250);
}

let introRun = 0;

function intro() {
  const run = ++introRun;
  resetClock();
  playIntro().then(() => {
    if (run === introRun) startClock(); // a newer intro takes over
  });
}

let lastIntro = performance.now();
intro();
ready = true;

// Replay the intro whenever OBS puts this browser source on the program output
// (switching to a scene that contains it). OBS fires `obsSourceActiveChanged` on
// window; outside OBS this never fires. Skips a replay right after one already
// played (e.g. the page just loaded because the scene became active).
window.addEventListener("obsSourceActiveChanged", (e) => {
  if (!e.detail?.active) return;
  if (leaving || performance.now() - lastIntro < 1500) return;
  lastIntro = performance.now();
  intro();
});

const channel = new BroadcastChannel("team_channel");
channel.onmessage = (event) => handleMessage(event.data);
onMessage(handleMessage);
window.addEventListener("storage", handleStorage);

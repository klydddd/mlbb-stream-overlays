// MVP screen controller (mvp-controller.html). Three screens: 1 team, 2 player, 3 hero.
// Names, photos and picks come from controller.html (js/mvpRoster.js answers "mvp-roster-request");
// stats from the stats bot's live `ingame-players` (WebSocket only, kept here in localStorage
// "mvp-live" so a reload after the game still has them). When the newest recorded game (Supabase) has
// the picked hero's post-match row (backend icon_match), its K/D/A, gold, items and duration win;
// otherwise the live stats, with its item names only when it is the same game. Picking a hero sends {type: "mvp", data}
// to mvp.html, and it is sent again whenever the live stats change. The player photo's zoom/move
// (localStorage "mvp-views", per player slot) goes as {type: "mvp-photo-view", view} while a
// slider is dragged, and in the full message once it is let go. The photo is the full-size copy
// when a controller.html has one ({type: "mvp-photo-request", key} -> "mvp-photo"), else its 600 px one.
import { send, onMessage, onOpen } from "./websocketClient.js?v=2";
import { mergePlayers, formatGold } from "./playerStatsCore.js?v=7";
import { getActiveTournamentId, latestTimeline } from "./heroStatsApi.js?v=5";
import { PICK_SLOTS, PLAYER_SLOTS, PHOTO_VIEW, findRow, mvpData, heroSlug, safeSrc, photoView, postRow } from "./mvpCore.js?v=3";
import { heroPick } from "./heroPickArt.js?v=1";
import { photoKey } from "./photoStore.js?v=1";

const $ = (id) => document.getElementById(id);
const channel = new BroadcastChannel("team_channel");

const load = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
};
const save = (key, value) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch { /* storage full: kept in memory only */ }
};

let roster = null; // the mvp-roster message
let live = load("mvp-live", { players: {}, clock: null });
let recorded = null; // the newest recorded game (a game_timelines row)
let pick = load("mvp-pick", {}); // {side, slot, hero}: what the screen shows / is being chosen
let views = load("mvp-views", {}); // player slot -> {zoom, x, y}
const fullPhotos = new Map(); // photoKey(600 px photo) -> full-size data URL
let lastSent = null;

const step = () => (!pick.side ? 1 : !pick.slot ? 2 : 3);
const teamName = (side) => roster?.teams?.[side] || side.toUpperCase();
const player = (slot) => roster?.players?.[slot] || {};
const viewOf = (slot) => photoView(views[slot]);

function post(msg) {
  channel.postMessage(msg);
  send(msg);
}

function requestRoster() {
  post({ type: "mvp-roster-request" });
}

async function loadRecorded() {
  try {
    const id = await getActiveTournamentId();
    recorded = id ? (await latestTimeline(id)) ?? null : null;
  } catch {
    recorded = null; // offline or no Supabase: live stats only
  }
  update();
}

// the live row for a hero of the picked team, plus how it was found
function rowFor(heroIndex) {
  return findRow(live.players, pick.side, player(pick.slot).name, heroIndex);
}

function build() {
  const index = PICK_SLOTS[pick.side].findIndex((n) => roster?.picks?.[n] === pick.hero);
  const { key } = rowFor(Math.max(index, 0));
  const p = player(pick.slot);
  const final = recorded?.final;
  return {
    ...mvpData({
      name: p.name, photo: fullPhotos.get(photoKey(p.photo)) ?? p.photo, hero: pick.hero,
      row: live.players[key], clock: live.clock,
      recorded: final?.players?.[key], recordedClock: recorded?.duration_s ?? final?.clock,
      post: postRow(final?.players, pick.side, pick.hero),
    }),
    photoView: viewOf(pick.slot),
  };
}

// to mvp.html, only when something changed (live stats arrive every few seconds)
function push(force) {
  if (step() !== 3 || !pick.hero || !roster) return;
  const msg = { type: "mvp", data: build() };
  const text = JSON.stringify(msg);
  if (!force && text === lastSent) return;
  lastSent = text;
  post(msg);
}

function card({ img, label, sub, side, chosen, onClick }) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `card${side ? ` ${side}` : ""}${chosen ? " chosen" : ""}`;
  const src = safeSrc(img);
  if (src) {
    const pic = document.createElement("img");
    pic.src = src;
    pic.alt = "";
    b.append(pic);
  }
  const name = document.createElement("span");
  name.className = "label";
  name.textContent = label;
  b.append(name);
  if (sub) {
    const s = document.createElement("span");
    s.className = "sub";
    s.textContent = sub;
    b.append(s);
  }
  b.addEventListener("click", onClick);
  return b;
}

// the card's stats: the post-match table's for this hero when read, else the live row's
function stats(key, hero) {
  const post = postRow(recorded?.final?.players, pick.side, hero);
  const p = post || live.players[key];
  if (!p || p.k == null) return "NO STATS";
  return `${p.k}/${p.d}/${p.a}  ·  ${formatGold(p.gold)} GOLD${post ? "  ·  FINAL" : ""}`;
}

// ---------- player photo zoom / move (screen 3) ----------
const SLIDERS = [["zoom", "ZOOM", "%"], ["x", "LEFT / RIGHT", ""], ["y", "DOWN / UP", ""]];

function showView() {
  const v = viewOf(pick.slot);
  for (const [k, , unit] of SLIDERS) {
    $("photo-view").querySelector(`input[data-k="${k}"]`).value = v[k];
    $("photo-view").querySelector(`output[data-k="${k}"]`).textContent = `${v[k]}${unit}`;
  }
}

function setView(v, full) {
  views = { ...views, [pick.slot]: photoView(v) };
  save("mvp-views", views);
  showView();
  if (pick.hero) post({ type: "mvp-photo-view", view: views[pick.slot] }); // the screen shows this player
  if (full) push(false);
}

function mountPhotoView() {
  const box = $("photo-view");
  for (const [k, label] of SLIDERS) {
    const [lo, hi] = PHOTO_VIEW[k];
    const row = document.createElement("label");
    row.className = "pv-row";
    row.innerHTML = `<span>${label}</span><input type="range" min="${lo}" max="${hi}" step="1" data-k="${k}"><output data-k="${k}"></output>`;
    box.append(row);
  }
  const reset = document.createElement("button");
  reset.type = "button";
  reset.textContent = "RESET";
  reset.addEventListener("click", () => setView({}, true));
  box.append(reset);
  box.addEventListener("input", (e) => {
    const k = e.target.dataset?.k;
    if (k) setView({ ...viewOf(pick.slot), [k]: Number(e.target.value) }, false);
  });
  box.addEventListener("change", () => push(false)); // slider let go: one full message, kept by mvp.html
}

function render() {
  const s = step();
  $("photo-view").hidden = s !== 3 || !player(pick.slot).photo;
  if (s === 3) showView();
  $("back").hidden = s === 1;
  $("status").textContent = roster ? "" : "WAITING FOR CONTROLLER.HTML IN THIS ROOM…";
  let title = "PICK THE TEAM";
  let note = "";
  let cards = [];
  if (s === 1) {
    cards = ["blue", "red"].map((side) => card({
      label: teamName(side), side,
      onClick: () => choose({ side }),
    }));
  } else if (s === 2) {
    title = `${teamName(pick.side)}: PICK THE PLAYER`;
    cards = PLAYER_SLOTS[pick.side].map((slot, i) => card({
      img: player(slot).photo, side: pick.side,
      label: player(slot).name || `PLAYER ${i + 1}`,
      onClick: () => choose({ side: pick.side, slot }),
    }));
  } else {
    const p = player(pick.slot);
    title = `${p.name || "PLAYER"}: PICK THE HERO`;
    const byName = rowFor(0).byName;
    note = byName
      ? `Stats: the bot's row named like ${p.name}.`
      : "Stats: no bot name matches this player, so each hero uses its pick order (1st pick = row 1).";
    if (pick.hero) note += " Shown on the MVP screen.";
    cards = PICK_SLOTS[pick.side].map((n, i) => {
      const hero = roster?.picks?.[n] || "";
      const b = card({
        img: heroPick(heroSlug(hero))?.img, side: pick.side,
        label: hero || "NO PICK",
        sub: stats(rowFor(i).key, hero),
        chosen: hero && hero === pick.hero,
        onClick: () => {
          pick = { ...pick, hero };
          save("mvp-pick", pick);
          push(true);
          render();
        },
      });
      b.disabled = !hero;
      return b;
    });
  }
  $("title").textContent = title;
  $("note").textContent = note;
  $("grid").className = `grid step-${s}`;
  $("grid").replaceChildren(...cards);
}

function choose(next) {
  pick = next;
  save("mvp-pick", pick);
  if (step() === 3) loadRecorded();
  requestRoster(); // names, photos and picks may have changed on controller.html
  render();
}

function update() {
  push(false);
  render();
}

$("back").addEventListener("click", () => {
  const { side, slot } = pick;
  choose(slot ? { side } : {});
});

function handle(data) {
  if (!data || typeof data !== "object") return;
  switch (data.type) {
    case "mvp-roster": {
      roster = data;
      const small = pick.slot && player(pick.slot).photo;
      if (small && !fullPhotos.has(photoKey(small))) post({ type: "mvp-photo-request", key: photoKey(small) });
      update();
      return;
    }
    case "mvp-photo":
      if (typeof data.key === "string" && safeSrc(data.data)?.startsWith("data:")) {
        fullPhotos.set(data.key, data.data);
        update();
      }
      return;
    case "ingame-players":
      live = { players: mergePlayers(live.players, data), clock: typeof data.clock === "number" ? data.clock : live.clock };
      save("mvp-live", live);
      update();
      return;
    case "tournament-stats-changed":
      loadRecorded();
      return;
    case "mvp-request":
      if (lastSent) post(JSON.parse(lastSent));
      else push(true);
  }
}

channel.addEventListener("message", (e) => handle(e.data));
onMessage(handle);
onOpen(requestRoster);
mountPhotoView();
requestRoster();
loadRecorded();
render();

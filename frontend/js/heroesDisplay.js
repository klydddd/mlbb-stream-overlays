// heroesDisplay.js — drives heroes-display.html (full lineup screen).
// Listens to the same sources as display.js: localStorage, BroadcastChannel("team_channel") and WebSocket.

import { heroes } from "./hero.js?v=4";
import { onMessage } from "./websocketClient.js?v=2";
import { goTo, PAGE_FOR } from "./overlayChain.js?v=3";
import { mountSponsorStrip } from "./sponsorStrip.js?v=3";
import { watchSeriesRace, DEFAULT_RACE } from "./seriesRace.js?v=3";
import { mountStateMirror } from "./stateMirror.js?v=2";
import { measureHead, framePhoto, createPhotoSettings } from "./photoFraming.js?v=1";

// keep this page's storage current with what arrives live (js/stateMirror.js)
mountStateMirror();

// Role icons: a chip in the card's top corner + a big faded glyph on empty cards.
const SHOW_ROLES = true;

const ROLE_IMG = {
  EXP: "Assets/defaults/EXP.png",
  GOLD: "Assets/defaults/GOLD.png",
  JG: "Assets/defaults/JG.png",
  MID: "Assets/defaults/MID.png",
  ROAM: "Assets/defaults/ROAM.png",
};

// Column layout mirrors display.html: blue reads EXP→ROAM, red is mirrored ROAM→EXP.
// pick = heroPick slot (1-10), player = player-name slot (1-10).
const LAYOUT = {
  blue: [
    { pick: 1, player: 1, role: "EXP" },
    { pick: 4, player: 2, role: "GOLD" },
    { pick: 5, player: 3, role: "JG" },
    { pick: 8, player: 4, role: "MID" },
    { pick: 9, player: 5, role: "ROAM" },
  ],
  red: [
    { pick: 10, player: 10, role: "ROAM" },
    { pick: 7, player: 9, role: "MID" },
    { pick: 6, player: 8, role: "JG" },
    { pick: 3, player: 7, role: "GOLD" },
    { pick: 2, player: 6, role: "EXP" },
  ],
};

// pips per team: race to 1/2/3 from the controller (js/seriesRace.js)
let MAX_WINS = DEFAULT_RACE;

const $ = (id) => document.getElementById(id);
const cardsByPick = {};   // pick slot -> card refs
const cardsByPlayer = {}; // player slot -> card refs

// ---------- Build cards ----------

function buildCards() {
  for (const side of ["blue", "red"]) {
    const wrap = $(`hd-cards-${side}`);
    LAYOUT[side].forEach(({ pick, player, role }) => {
      const card = document.createElement("div");
      card.className = "card";
      // Intro stagger order: outer edges first, converging on the center
      // (both teams animate at the same time, mirrored).
      const pos = LAYOUT[side].findIndex((c) => c.pick === pick); // 0..4, left to right
      card.style.setProperty("--i", side === "blue" ? pos : 4 - pos);
      const roleGlyph = SHOW_ROLES ? ` style="background-image:url('${ROLE_IMG[role]}')"` : "";
      const roleIcon = SHOW_ROLES
        ? `<div class="card-role"><span class="card-role-icon" style="background-image:url('${ROLE_IMG[role]}')"></span></div>`
        : "";
      card.innerHTML = `
        <div class="card-placeholder"${roleGlyph}></div>
        <div class="card-art"></div>
        <div class="card-glow"></div>
        <div class="card-photo"></div>
        <div class="card-hero-name"></div>
        ${roleIcon}
        <div class="card-player"></div>`;
      wrap.appendChild(card);

      const refs = {
        side,
        card,
        art: card.querySelector(".card-art"),
        heroName: card.querySelector(".card-hero-name"),
        photo: card.querySelector(".card-photo"),
        player: card.querySelector(".card-player"),
        current: "",
        timers: [],
      };
      cardsByPick[pick] = refs;
      cardsByPlayer[player] = refs;
    });
  }
}

// ---------- Updaters ----------

function stopAnimations(refs) {
  refs.timers.forEach((t) => clearTimeout(t));
  refs.timers = [];
  refs.card.classList.remove("glowing");
}

// Same behaviour as hero.js: float + glow after the reveal (the glow is CSS only,
// .glowing in heroes-display.css, with a random rhythm per card), plus a team-colored
// flash when the pick arrives live (not on page load).
function animatePick(refs, img, flash) {
  if (flash) {
    const cls = `${refs.side}-select`;
    refs.card.classList.remove(cls);
    void refs.card.offsetWidth; // restart the animation
    refs.card.classList.add(cls);
    refs.timers.push(setTimeout(() => refs.card.classList.remove(cls), 1000));
  }

  refs.timers.push(setTimeout(() => {
    img.classList.add("float");
    refs.card.style.setProperty("--glow-duration", `${(8 + Math.random() * 4).toFixed(2)}s`);
    refs.card.style.setProperty("--glow-delay", `${(-Math.random() * 12).toFixed(2)}s`);
    refs.card.classList.add("glowing");
  }, 900));
}

function setPick(slot, heroName, flash = true) {
  const refs = cardsByPick[slot];
  if (!refs) return;

  const name = (heroName || "").trim();
  const hero = name ? heroes.find((h) => h.name.toLowerCase() === name.toLowerCase()) : null;
  const key = hero ? hero.name : "";
  if (refs.current === key) return; // avoid replaying the reveal animation
  refs.current = key;

  stopAnimations(refs);
  refs.art.innerHTML = "";
  refs.heroName.textContent = "";
  refs.card.classList.toggle("picked", !!hero);
  if (!hero) return;

  const img = document.createElement("img");
  img.src = hero.img;
  img.alt = hero.name;
  refs.art.appendChild(img);

  // Re-insert the name so its slide-in animation replays
  const nameEl = refs.heroName.cloneNode(false);
  nameEl.textContent = hero.name;
  refs.heroName.replaceWith(nameEl);
  refs.heroName = nameEl;

  animatePick(refs, img, flash);
}

function setPlayerName(slot, value) {
  const refs = cardsByPlayer[slot];
  if (refs) refs.player.textContent = value || `PLAYER ${slot}`;
}

// Player photo (cut-out) layered over the hero art, keyed by player slot.
function setPhoto(slot, data) {
  const refs = cardsByPlayer[slot];
  if (!refs) return;
  refs.photo.innerHTML = "";
  refs.photoImg = null;
  refs.head = null;
  refs.card.classList.toggle("has-photo", !!data);
  if (!data) return;
  const img = document.createElement("img");
  img.alt = "";
  img.onload = () => {
    if (refs.photoImg !== img) return; // replaced meanwhile
    refs.head = measureHead(img);
    layoutPhoto(slot);
  };
  img.src = data;
  refs.photoImg = img;
  refs.photo.appendChild(img);
}

// ---------- Photo framing (head alignment, zoom, pan: js/photoFraming.js) ----------
const photoSettings = createPhotoSettings();

// Places the photo inside its frame (everything above the name bar; the photo region is the
// bottom 60% of the card) in pixels.
function layoutPhoto(slot) {
  const refs = cardsByPlayer[slot];
  const img = refs?.photoImg;
  if (!img || !img.naturalWidth) return;
  const { autoAlign, z, pan, panX } = photoSettings.forSlot(slot);
  const box = framePhoto({
    W: refs.photo.clientWidth,
    FH: refs.photo.clientHeight,
    RH: refs.card.clientHeight * 0.6,
    w: img.naturalWidth,
    h: img.naturalHeight,
    head: autoAlign ? refs.head : null,
    z, pan, panX,
  });
  img.style.width = `${box.width.toFixed(1)}px`;
  img.style.height = `${box.height.toFixed(1)}px`;
  img.style.left = `${box.left.toFixed(1)}px`;
  img.style.top = `${box.top.toFixed(1)}px`;
}

function layoutPhotos() {
  for (let i = 1; i <= 10; i++) layoutPhoto(i);
}

function clearPhotos() {
  for (let i = 1; i <= 10; i++) setPhoto(i, null);
}

function setText(ids, value) {
  ids.forEach((id) => {
    const el = $(id);
    if (el) el.textContent = value;
  });
}

const setBlueName = (v) => setText(["hd-blue-team-name"], v || "BLUE TEAM");
const setRedName = (v) => setText(["hd-red-team-name"], v || "RED TEAM");
const setRound = (v) => setText(["hd-round-name", "hd-ribbon-round"], v || "PLAYOFFS");
const setMatch = (v) => setText(["hd-match-number", "hd-ribbon-match"], v || "0");
const setGame = (v) => setText(["hd-game-number", "hd-ribbon-game"], v || "0");

function setLogo(side, data) {
  const box = $(`hd-logo-${side}`);
  if (!box) return;
  box.innerHTML = "";
  if (!data) return;
  const img = document.createElement("img");
  img.src = data;
  img.alt = "";
  box.appendChild(img);
}

// Reuses the "blue-score" / "red-score" localStorage keys that clear.js already resets.
const shownScore = { blue: 0, red: 0 };

function setScore(side, value) {
  shownScore[side] = parseInt(value, 10) || 0;
  const wins = Math.max(0, Math.min(MAX_WINS, shownScore[side]));
  const box = document.getElementById(`hd-pips-${side}`);
  // one pip per win needed (race to 1/2/3)
  if (box.children.length !== MAX_WINS) {
    box.replaceChildren(...Array.from({ length: MAX_WINS }, () => {
      const pip = document.createElement("span");
      pip.className = "pip";
      return pip;
    }));
  }
  box.querySelectorAll(".pip").forEach((pip, i) => {
    // Blue fills from the inside (next to the name), red mirrors it.
    const idx = side === "blue" ? i : MAX_WINS - 1 - i;
    pip.classList.toggle("won", idx < wins);
  });
}

// ---------- Clearers ----------

function clearNames() {
  for (let i = 1; i <= 10; i++) setPlayerName(i, "");
}

function clearPicks() {
  for (let i = 1; i <= 10; i++) setPick(i, "");
}

function clearScores() {
  setScore("blue", 0);
  setScore("red", 0);
}

// ---------- Initial state from localStorage ----------

function loadFromStorage() {
  const ls = (k) => localStorage.getItem(k);

  setBlueName(ls("blue-team-name"));
  setRedName(ls("red-team-name"));
  setRound(ls("round-name"));
  setMatch(ls("match-number"));
  setGame(ls("game-number"));
  setLogo("blue", ls("logo-blue"));
  setLogo("red", ls("logo-red"));
  setScore("blue", ls("blue-score"));
  setScore("red", ls("red-score"));
  photoSettings.load(ls);

  for (let i = 1; i <= 10; i++) {
    setPlayerName(i, ls(`player-name-${i}`));
    setPhoto(i, ls(`player-photo-${i}`));
    setPick(i, ls(`heroPick-${i}`), false);
  }
}

// ---------- Outro (before the controller switches this source to another page) ----------
// The css intro in reverse: cards drop below the frame (center cards first, the edges
// last), the ribbon closes to its middle, the team plates slide off their sides, and
// the corner labels and sponsor strip go up. Slides and wipes only, no opacity (OBS
// shows half-transparent panels as grey). `translate` matches the intro keyframes.
let leaving = false;

function playOutro(done) {
  if (leaving) return; // the same message comes over BroadcastChannel and WebSocket
  leaving = true;
  const EASE = "cubic-bezier(0.55, 0, 0.75, 0.2)";
  let end = 0;
  const go = (el, keyframes, delay, duration) => {
    if (!el) return;
    el.animate(keyframes, { duration, delay, easing: EASE, fill: "forwards" });
    end = Math.max(end, delay + duration);
  };
  document.querySelectorAll(".card").forEach((card) => {
    const i = Number(card.style.getPropertyValue("--i")) || 0; // 0 = outer edge .. 4 = center
    go(card, [{ translate: "0 0" }, { translate: "0 120%" }], (4 - i) * 60, 420);
  });
  go(document.querySelector(".ribbon"), [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 50% 0 50%)" }], 250, 320);
  go(document.querySelector(".team-plate.blue"), [{ translate: "0 0" }, { translate: "-1100px 0" }], 380, 450);
  go(document.querySelector(".team-plate.red"), [{ translate: "0 0" }, { translate: "1100px 0" }], 380, 450);
  go(document.querySelector(".center-logo"), [{ translate: "0 0" }, { translate: "0 -320px" }], 380, 420);
  document.querySelectorAll(".corner").forEach((el) =>
    go(el, [{ translate: "0 0" }, { translate: "0 -90px" }], 420, 320));
  const strip = document.getElementById("hd-sponsors");
  if (strip && !strip.hidden) go(strip, [{ translate: "0 0" }, { translate: "0 -110%" }], 480, 320);
  const ground = document.querySelector(".hd-ground"); // backdrop wipes up last
  go(ground, [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 0 100% 0)" }], end, 300);
  setTimeout(done, end + 60);
}

// ---------- Message handling (BroadcastChannel + WebSocket) ----------

function handleMessage(data) {
  if (!data || typeof data !== "object") return;

  switch (data.type) {
    case "hero-swap": // js/swap.js: two players on one team traded heroes
      Object.entries(data.picks || {}).forEach(([slot, name]) => setPick(parseInt(slot, 10), name));
      return;
    case "switch":
      if (data.blueTeamName !== undefined) setBlueName(data.blueTeamName);
      if (data.redTeamName !== undefined) setRedName(data.redTeamName);
      for (let i = 1; i <= 10; i++) {
        const n = data.names?.[`input-name-${i}`];
        if (n !== undefined) setPlayerName(i, n);
        const p = data.picks?.[`pick-${i}`];
        if (p !== undefined) setPick(i, p, false);
      }
      return;
    // page switches from the controller (js/overlayChain.js), same room; outro first
    case "show-draft-display": // SHOW DRAFT / timer RESET
      playOutro(() => goTo("display.html"));
      return;
    case "show-ingame-display":
      playOutro(() => goTo("gameDisplay.html"));
      return;
    case "show-cams-display":
      playOutro(() => goTo("cams.html"));
      return;
    case "show-tactical-pause":
    case "show-technical-pause":
      playOutro(() => goTo(PAGE_FOR[data.type]));
      return;
    case "reset":
      setBlueName("");
      setRedName("");
      setLogo("blue", null);
      setLogo("red", null);
      clearNames();
      clearPicks();
      clearScores();
      photoSettings.message(data);
      clearPhotos();
      return;
    case "clear-names":
      clearNames();
      return;
    case "clear-picks":
      clearPicks();
      return;
    case "clear-scores":
      clearScores();
      return;
    case "score-update":
      if (data.team === "blue" || data.team === "red") setScore(data.team, data.value);
      return;
    case "logo-update":
      setLogo(data.team, data.data);
      return;
    case "player-photo":
      setPhoto(data.slot, data.data);
      return;
    case "photo-align":
    case "photo-offset-x":
    case "photo-offset":
    case "photo-zoom":
      photoSettings.message(data);
      layoutPhotos();
      return;
    case "clear-player-photos":
      photoSettings.message(data);
      clearPhotos();
      return;
    case "clear-logos":
      setLogo("blue", null);
      setLogo("red", null);
      return;
    case "ai_prediction":
      if (data.data?.slot_type === "pick" && data.data.name) {
        setPick(data.data.slot_index, data.data.name);
      }
      return;
  }

  if (data.blueTeamName !== undefined) setBlueName(data.blueTeamName);
  if (data.redTeamName !== undefined) setRedName(data.redTeamName);
  if (data.roundName !== undefined) setRound(data.roundName);
  if (data.matchNumber !== undefined) setMatch(data.matchNumber);
  if (data.gameNumber !== undefined) setGame(data.gameNumber);

  for (let i = 1; i <= 10; i++) {
    if (data[`input-name-${i}`] !== undefined) setPlayerName(i, data[`input-name-${i}`]);
  }

  if (data.heroPick !== undefined) {
    setPick(data.heroPick.index, data.heroPick.name);
  }
}

// ---------- Storage events (other tabs on the same origin) ----------

function handleStorage(e) {
  const k = e.key;
  if (!k) return;
  const v = e.newValue;

  if (k.startsWith("heroPick-")) return setPick(parseInt(k.split("-")[1], 10), v);
  if (k.startsWith("player-name-")) return setPlayerName(parseInt(k.split("-")[2], 10), v);
  if (k.startsWith("player-photo-")) return setPhoto(parseInt(k.split("-")[2], 10), v);
  if (photoSettings.storage(k, v)) return layoutPhotos();

  switch (k) {
    case "blue-team-name": return setBlueName(v);
    case "red-team-name": return setRedName(v);
    case "round-name": return setRound(v);
    case "match-number": return setMatch(v);
    case "game-number": return setGame(v);
    case "logo-blue": return setLogo("blue", v);
    case "logo-red": return setLogo("red", v);
    case "blue-score": return setScore("blue", v);
    case "red-score": return setScore("red", v);
  }
}

// ---------- Boot ----------

// Scale the 1920x1080 stage to fit the window / OBS source (keeps 16:9, top-left anchored)
function fitStage() {
  const stage = document.querySelector(".stage");
  stage.style.transform = `scale(${Math.min(window.innerWidth / 1920, window.innerHeight / 1080)})`;
}
window.addEventListener("resize", fitStage);
fitStage();

buildCards();
loadFromStorage();
watchSeriesRace((value) => {
  MAX_WINS = value;
  setScore("blue", shownScore.blue);
  setScore("red", shownScore.red);
});

const channel = new BroadcastChannel("team_channel");
channel.onmessage = (event) => handleMessage(event.data);
onMessage(handleMessage);
window.addEventListener("storage", handleStorage);

// ---------- Sponsor strip on top (js/sponsorStrip.js) ----------
// While it has logos, .stage.has-strip shrinks the lineup to fit under it (css).
mountSponsorStrip(document.getElementById("hd-sponsors"), {
  onChange: (shown) => document.querySelector(".stage")?.classList.toggle("has-strip", shown),
});

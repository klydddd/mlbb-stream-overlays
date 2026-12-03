// draftPlayerPhotos.js — shows a player's photo in their pick slot on display.html.
// Classic layout: in the card behind the hero (.pick-section-background), only while that slot
// is the active pick (activePick.js adds .blue-picks / .red-picks); the hero portrait in the
// foreground covers it once the hero locks in.
// Camera layout (js/draftLayout.js): the photo moves into a frame in front of the hero art
// (.cam-photo in the front .player-pick), shown only while the slot is picking, and is
// placed with the heroes screen's head alignment, zoom and pan (js/photoFraming.js).
//
// Photos come from the controller's player photos (js/playerPhotos.js):
//   localStorage "player-photo-N"  +  message { type: "player-photo", slot, data }
// Slots map to players by row, same as the name row under the picks:
//   blue pick slots 1,4,5,8,9 -> players 1-5, red pick slots 10,7,6,3,2 -> players 6-10.

import { onMessage } from "./websocketClient.js?v=2";
import { phaseVisual } from "./draftPhaseCore.js";
import { measureHead, framePhoto, createPhotoSettings } from "./photoFraming.js?v=1";
import { onDraftLayout } from "./draftLayout.js?v=1";

const PICK_TO_PLAYER = { 1: 1, 4: 2, 5: 3, 8: 4, 9: 5, 10: 6, 7: 7, 6: 8, 3: 9, 2: 10 };

const photos = {}; // player slot -> <img>
const slots = {};  // player slot -> { card (behind), frame (.cam-photo, in front), head }
const settings = createPhotoSettings();
let camera = false;

for (const [pick, player] of Object.entries(PICK_TO_PLAYER)) {
  const container = document.querySelector(`.pick-section-background .pick-${pick}`);
  const front = document.getElementById(`hero-${pick}`)?.parentElement;
  if (!container || !front) continue;
  const img = document.createElement("img");
  img.className = "draft-player-photo";
  img.alt = "";
  img.onload = () => {
    slots[player].head = measureHead(img);
    placePhoto(player);
  };
  container.appendChild(img);
  const frame = document.createElement("div");
  frame.className = "cam-photo"; // shown by css while the slot is .slot-active
  front.appendChild(frame);
  photos[player] = img;
  slots[player] = { card: container, frame, head: null };
}

// Camera layout: into the front frame, sized in px (photo region = bottom 64% of the card).
// Classic: back into the card behind the hero (under the active-slot glow), css-sized.
function placePhoto(player) {
  const img = photos[player];
  const { card, frame, head } = slots[player];
  if (!camera) {
    if (img.parentElement !== card) card.insertBefore(img, card.querySelector(":scope > .pick-fx-glow"));
    img.removeAttribute("style");
    return;
  }
  if (img.parentElement !== frame) frame.appendChild(img);
  if (!img.naturalWidth || !frame.clientWidth) return;
  const { autoAlign, z, pan, panX } = settings.forSlot(player);
  const box = framePhoto({
    W: frame.clientWidth,
    FH: frame.clientHeight,
    RH: frame.parentElement.clientHeight * 0.64,
    w: img.naturalWidth,
    h: img.naturalHeight,
    head: autoAlign ? head : null,
    z, pan, panX,
  });
  img.style.width = `${box.width.toFixed(1)}px`;
  img.style.height = `${box.height.toFixed(1)}px`;
  img.style.left = `${box.left.toFixed(1)}px`;
  img.style.top = `${box.top.toFixed(1)}px`;
}

const placeAll = () => Object.keys(photos).forEach(placePhoto);
window.addEventListener("resize", placeAll);

onDraftLayout((layout) => {
  camera = layout === "camera";
  // after the layout's css has applied, so the frames have their size
  requestAnimationFrame(placeAll);
});

function setPhoto(slot, data) {
  const img = photos[slot];
  if (!img) return;
  slots[slot].head = null;
  if (data) img.src = data;
  else img.removeAttribute("src");
  slots[slot].card.classList.toggle("has-player-photo", !!data);
}

function clearPhotos() {
  for (let i = 1; i <= 10; i++) setPhoto(i, null);
}

// DRAFT PHOTO ZOOM from the controller, in % (localStorage "draft-photo-zoom",
// message { type: "draft-photo-zoom", value })
function setZoom(value) {
  const v = Number.isFinite(+value) && +value > 0 ? +value : 100;
  document.documentElement.style.setProperty("--draft-photo-zoom", String(v / 100));
}

function handleMessage(msg) {
  if (!msg || typeof msg !== "object") return;
  if (settings.message(msg)) placeAll();
  if (msg.type === "player-photo") setPhoto(Number(msg.slot), msg.data);
  else if (msg.type === "draft-photo-zoom") setZoom(msg.value);
  else if (msg.type === "clear-player-photos" || msg.type === "reset") clearPhotos();
}

function readStorage(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

settings.load(readStorage);
for (let i = 1; i <= 10; i++) setPhoto(i, readStorage(`player-photo-${i}`));
setZoom(readStorage("draft-photo-zoom") ?? 100);

new BroadcastChannel("team_channel").addEventListener("message", (e) => handleMessage(e.data));
onMessage(handleMessage);

window.addEventListener("storage", (e) => {
  if (e.key === null) { // localStorage.clear()
    clearPhotos();
    setZoom(100);
    settings.message({ type: "reset" });
    return;
  }
  if (settings.storage(e.key, e.newValue)) return placeAll();
  if (e.key === "draft-photo-zoom") return setZoom(e.newValue ?? 100);
  if (e.key.startsWith("player-photo-")) setPhoto(parseInt(e.key.split("-")[2], 10), e.newValue);
});

// ---------- Lock-in reveal (start of the final phase) ----------
// When the controller enters the final phase it sends { type: "draft-locked-in" }:
// every player with a photo gets it wiped up over their hero portrait for ~3s while
// the center text reads LOCKED IN, then the photos wipe away and the heroes are back.
// Cards are opaque (no opacity fades) so OBS composites them cleanly.
const LOCKIN_HOLD_MS = 3000;
const EASE_OUT = "cubic-bezier(0.22, 1, 0.36, 1)";
const EASE_IN = "cubic-bezier(0.55, 0, 0.75, 0.2)";
let lockInPlaying = false;

export function playLockIn() {
  if (lockInPlaying) return; // message arrives via both BroadcastChannel and WebSocket
  if (camera) return; // the photos are already in front of the heroes
  const cards = [];
  for (const [pick, player] of Object.entries(PICK_TO_PLAYER)) {
    const data = photos[player]?.getAttribute("src");
    const slot = document.getElementById(`hero-${pick}`);
    if (!data || !slot) continue;
    const card = document.createElement("div");
    card.className = `lockin-card ${player <= 5 ? "lockin-blue" : "lockin-red"}`;
    const img = document.createElement("img");
    img.src = data;
    img.alt = "";
    card.appendChild(img);
    slot.appendChild(card);
    cards.push({ card, img, player });
  }
  if (!cards.length) return;
  lockInPlaying = true;

  const label = document.getElementById("pickOrBan");
  if (label) label.textContent = "LOCKED IN";

  // Reveal from both outer edges in to the center. Player numbers run left to right
  // across the screen (blue 1-5, red 6-10), so step 0 is players 1 and 10, step 4 is 5 and 6.
  const step = (player) => (player <= 5 ? player - 1 : 10 - player);
  cards.forEach(({ card, img, player }) => {
    const delay = step(player) * 90;
    card.animate(
      [{ clipPath: "inset(100% 0 0 0)" }, { clipPath: "inset(0 0 0 0)" }],
      { duration: 550, delay, easing: EASE_OUT, fill: "both" }
    );
    img.animate(
      [{ transform: "translateY(24px) scale(1.06)" }, { transform: "none" }],
      { duration: 1000, delay, easing: EASE_OUT, fill: "both" }
    );
  });

  // hold, then wipe the photos back down (same sides-to-center order) to show the heroes
  setTimeout(() => {
    const exits = cards.map(({ card, player }) =>
      card.animate(
        [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(100% 0 0 0)" }],
        { duration: 400, delay: step(player) * 60, easing: EASE_IN, fill: "forwards" }
      ).finished.catch(() => {})
    );
    Promise.all(exits).then(() => {
      cards.forEach(({ card }) => card.remove());
      // back to the current phase's label (the phase may have changed while the photos showed)
      if (label && label.textContent === "LOCKED IN") {
        label.textContent = phaseVisual(localStorage.getItem("phase-number")).label;
      }
      lockInPlaying = false;
    });
  }, LOCKIN_HOLD_MS);
}

function handleLockIn(msg) {
  if (msg?.type === "draft-locked-in") playLockIn();
}
new BroadcastChannel("team_channel").addEventListener("message", (e) => handleLockIn(e.data));
onMessage(handleLockIn);

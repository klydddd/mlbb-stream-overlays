// activePick.js — highlights the active ban / pick slot on display.html, sets the
// BANNING / PICKING label, the turn arrows and the progress bar colour.
//
// The phase comes from localStorage "phase-number" (js/timer.js on the controller). With a
// second controller, js/stateMirror.js saves its "draft-phase" message there and re-dispatches
// the change as a storage event, so both paths end up here. Every change (and the page load)
// clears all highlights and applies the phase from scratch (js/draftPhaseCore.js), so a reload,
// a timer RESET or a skipped phase can't leave an old slot lit.
import { phaseVisual } from "./draftPhaseCore.js";

const bluePickIdentifier = document.querySelector("#triangle-left");
const redPickIdentifier = document.querySelector("#triangle-right");
const progressBar = document.querySelector("#progressFill");
const phaseTexts = document.getElementById("pickOrBan");

// Effect layers for the active pick slot (styled in display.css, shown only while the
// slot has .blue-picks / .red-picks). Added once per slot, on first use: the backdrop
// goes first so it sits under the role icon and player photo, the glow goes last.
function ensurePickFx(div) {
  if (div.querySelector(":scope > .pick-fx-glow")) return;
  const backdrop = document.createElement("div");
  backdrop.className = "pick-fx-backdrop";
  const glow = document.createElement("div");
  glow.className = "pick-fx-glow";
  glow.innerHTML =
    '<i class="pick-fx-base"></i><i class="pick-fx-bloom"></i><i class="pick-fx-edge"></i>' +
    '<i class="pick-fx-sparks-b"></i><i class="pick-fx-sparks-a"></i>';
  div.prepend(backdrop);
  div.append(glow);
}

let shown = null; // last phase applied

function applyPhase(phase, { onLoad = false } = {}) {
  const n = parseInt(phase, 10) || 0;
  if (n === shown) return;
  shown = n;
  // before the draft starts, a fresh page keeps its own "DRAFTING" text and arrows
  if (onLoad && n < 1) return;

  const v = phaseVisual(n);
  document.querySelectorAll(".bans").forEach((el) => el.classList.remove("bans"));
  document.querySelectorAll(".blue-picks, .red-picks").forEach((el) => el.classList.remove("blue-picks", "red-picks"));
  document.querySelectorAll(".player-pick.slot-active").forEach((el) => el.classList.remove("slot-active"));

  v.bans.forEach((i) => document.querySelector(`.ban-${i}`)?.classList.add("bans"));
  [[v.bluePicks, "blue-picks"], [v.redPicks, "red-picks"]].forEach(([slots, cls]) => {
    slots.forEach((i) => {
      const div = document.querySelector(`.pick-${i}`);
      if (!div) return;
      ensurePickFx(div);
      div.classList.add(cls);
      // the front slot too: the camera layout shows the player photo there (css/display.css)
      document.getElementById(`hero-${i}`)?.parentElement.classList.add("slot-active");
    });
  });

  // the lock-in reveal (js/draftPlayerPhotos.js) owns the label while it plays
  if (phaseTexts.textContent !== "LOCKED IN") phaseTexts.textContent = v.label;
  bluePickIdentifier.style.opacity = v.blueArrow;
  redPickIdentifier.style.opacity = v.redArrow;
  // "blue" / "red" in the phase's bar colour mean the theme's team colours (css/chrome.css)
  if (v.bar || n < 1) progressBar.style.background = v.bar.replace(/\b(blue|red)\b/g, "var(--ct-$1)");
}

const readPhase = () => {
  try { return localStorage.getItem("phase-number"); } catch { return null; }
};

window.addEventListener("storage", (e) => {
  if (e.key === "phase-number" || e.key === null) applyPhase(readPhase());
});

applyPhase(readPhase(), { onLoad: true });

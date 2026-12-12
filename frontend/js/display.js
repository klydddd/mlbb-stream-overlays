import { heroes, updateBanPick, updateHeroPick, updateHeroPickSilent } from "./hero.js?v=5";
import { onMessage } from "./websocketClient.js?v=2";
import { goTo, PAGE_FOR } from "./overlayChain.js?v=4";
import { watchSeriesRace, DEFAULT_RACE } from "./seriesRace.js?v=3";
import { mountStateMirror } from "./stateMirror.js?v=4";

// Save what arrives over BroadcastChannel / WebSocket, so this page (and the heroes / in-game
// pages it switches to) reload with it. The draft phase has no message handler of its own
// here: js/activePick.js and js/displayTimer.js follow these two keys as storage events.
mountStateMirror({ notify: ["phase-number", "draftState"] });

const isFinalPhase = () => localStorage.getItem("phase-number") === "18";

const blueName = localStorage.getItem(`blue-team-name`);
const redName = localStorage.getItem(`red-team-name`);
const roundName = document.getElementById('roundName');

// Long round names ("LOWER BRACKET FINALS") shrink until they fit the center column instead
// of running into the bans. Runs on every text change (any path that sets it), on a layout
// switch (the camera layout's column is narrower), on resize and once the fonts have loaded.
function fitRoundName() {
  roundName.style.fontSize = "";
  const room = roundName.clientWidth;
  const need = roundName.scrollWidth;
  if (!room || need <= room) return;
  const size = parseFloat(getComputedStyle(roundName).fontSize);
  roundName.style.fontSize = `${Math.max(12, Math.floor(size * room / need))}px`;
}
new MutationObserver(fitRoundName).observe(roundName, { childList: true, characterData: true, subtree: true });
document.addEventListener("draft-layout", () => requestAnimationFrame(fitRoundName));
window.addEventListener("resize", fitRoundName);
document.fonts?.ready.then(fitRoundName);

const resetText = (id, fallback) => {
  const el = document.getElementById(id);
  if (el) el.textContent = fallback;
};

// Hero swaps (js/swap.js) re-render the two picks silently: no voiceline and no
// hero stats pop-up, since nobody locked anything in.
function applyHeroSwap(picks) {
  Object.entries(picks || {}).forEach(([slot, name]) => {
    const i = parseInt(slot, 10);
    if (i >= 1 && i <= 10) updateHeroPickSilent(i - 1, name || "");
  });
}

function handleIncomingMessage(data) {
  switch (data.type) {
    case "hero-swap":
      applyHeroSwap(data.picks);
      return;
    case "switch":
      const blue = document.getElementById("blue-team-name");
      const red = document.getElementById("red-team-name");

      if (blue) blue.textContent = data.blueTeamName || "Blue Team Name";
      if (red) red.textContent = data.redTeamName || "Red Team Name";

      // 1. Swap player names
      for (let i = 1; i <= 10; i++) {
        if (data.names?.[`input-name-${i}`] !== undefined) {
          const name = document.getElementById(`name-${i}`);
          if (name) name.textContent = data.names[`input-name-${i}`] || `Player ${i}`;
        }
      }

      // 2. Swap hero picks (and render portraits silently)
      for (let i = 1; i <= 10; i++) {
        if (data.picks?.[`pick-${i}`] !== undefined) {
          updateHeroPickSilent(i - 1, data.picks[`pick-${i}`]);
        }
      }

      // 3. Swap bans (and render grayscale ban portraits)
      for (let i = 1; i <= 10; i++) {
        if (data.bans?.[`ban-${i}`] !== undefined) {
          updateBanPick(i - 1, data.bans[`ban-${i}`]);
        }
      }
      return;
    case "show-ingame-display":
      // SHOW INGAME on the controller (heroes screen skipped): outro, then the live HUD
      playOutro(() => goTo("gameDisplay.html"));
      return;
    case "show-cams-display":
      // SHOW CAMS on the controller: outro, then the caster cams screen
      playOutro(() => goTo("cams.html"));
      return;
    case "show-tactical-pause":
    case "show-technical-pause":
    case "show-postgame-summary":
    case "show-postgame-timeline":
      playOutro(() => goTo(PAGE_FOR[data.type]));
      return;
    case "show-heroes-display":
      // Last phase countdown finished: play the outro, then switch to the lineup screen (same room)
      playOutro(() => goTo("heroes-display.html"));
      return;
    case "reset":
      resetText("blue-team-name", "Blue Team Name");
      resetText("red-team-name", "Red Team Name");

      for (let i = 1; i <= 4; i++) {
        resetText(`team-logo-${i}`, ``);
      }
      document.querySelectorAll(".logo-name-bg").forEach(el => el.textContent = "");

      clearNames();
      clearPicks();
      clearBans();
      clearScores();
      return;
    case "score-update":
      // ADD / DEDUCT SCORE on the controller (js/ingame.js)
      if (data.team === "blue" || data.team === "red") setScore(data.team, data.value);
      return;
    case "clear-names":
      clearNames();
      break;
    case "clear-picks":
      clearPicks();
      break;
    case "clear-bans":
      clearBans();
      break;
    case "clear-scores":
      clearScores();
      break;
    case "clear-cam-links":
      // Nothing to clear on display side for cam links
      break;
    case "ai_prediction":
      // Handle AI hero prediction from the Python multi-scanner bot
      if (data.data && data.data.name) {
        const heroName = data.data.name;
        const slotType = data.data.slot_type; // 'ban' or 'pick'
        const slotIndex = data.data.slot_index; // 1-10 for picks, 1-6 for bans
        const slotName = data.data.slot; // e.g., 'pick-1', 'ban-3'

        if (slotType === 'ban') {
          // Bans: the bot scans ban-1 to ban-10, the same slot numbers as the display
          const displayIndex = slotIndex - 1;
          if (displayIndex >= 0 && displayIndex <= 9) {
            updateBanPick(displayIndex, heroName);
            console.log(` AI Ban: ${heroName} → ${slotName} (display index ${displayIndex})`);
          }
        } else if (slotType === 'pick') {
          // Picks: pick-1 to pick-10 map directly to indices 0-9
          // pick-1,2,3,4,5 are blue side (indices 0,1,2,3,4)
          // pick-6,7,8,9,10 are red side (indices 5,6,7,8,9)
          const displayIndex = slotIndex - 1; // Convert 1-based to 0-based
          if (displayIndex >= 0 && displayIndex <= 9) {
            updateHeroPick(displayIndex, heroName, false);
            console.log(` AI Pick: ${heroName} → ${slotName} (display index ${displayIndex})`);
          }
        }
      }
      break;
  }

  if (data.blueTeamName !== undefined) {
    const blueDiv = document.getElementById("blue-team-name");
    if (blueDiv) blueDiv.textContent = data.blueTeamName || "Blue Team Name";
  }

  if (data.redTeamName !== undefined) {
    const redDiv = document.getElementById("red-team-name");
    if (redDiv) redDiv.textContent = data.redTeamName || "Red Team Name";
  }

  for (let i = 1; i <= 10; i++) {
    if (data[`pick-${i}`] !== undefined) {
      const heroDiv = document.getElementById(`hero-name-${i}`);
      if (heroDiv) heroDiv.textContent = data[`pick-${i}`] || `Pick ${i}`;
    }
  }

  for (let i = 1; i <= 10; i++) {
    if (data[`input-name-${i}`] !== undefined) {
      const nameDiv = document.getElementById(`name-${i}`);
      if (nameDiv) nameDiv.textContent = data[`input-name-${i}`] || `Player ${i}`;
    }
  }

  if (data.gameNumber !== undefined) {
    const gn = document.getElementById("gameNumber");
    if (gn) gn.textContent = data.gameNumber;
  }

  if (data.matchNumber !== undefined) {
    const mn = document.getElementById("matchNumber");
    if (mn) mn.textContent = data.matchNumber;
  }

  if (data.roundName !== undefined) {
    const rn = document.getElementById("roundName");
    if (rn) rn.textContent = data.roundName;
  }

  // Handle hero picks via WebSocket (the final phase renders silently, as on the storage path)
  if (data.heroPick !== undefined) {
    const { index, name } = data.heroPick;
    if (isFinalPhase()) updateHeroPickSilent(index - 1, name || "");
    else updateHeroPick(index - 1, name, false);
  }

  // Handle bans via WebSocket
  if (data.banPick !== undefined) {
    const { index, name } = data.banPick;
    updateBanPick(index - 1, name);
  }
}

function initializeHeroNames() {
  for (let i = 1; i <= 10; i++) {
    const heroNameP = document.getElementById(`hero-name-${i}`);
    if (heroNameP && heroNameP.textContent.trim() === '') {
      heroNameP.parentElement.style.opacity = '0';
      heroNameP.parentElement.style.pointerEvents = 'none';
      heroNameP.parentElement.style.height = '0';
      heroNameP.parentElement.style.overflow = 'hidden';
    }
  }
}

// textContent, not innerHTML: names are typed text, never markup
function initializeSavedTeamNames() {
  resetText("blue-team-name", blueName || "BLUE TEAM NAME");
  resetText("red-team-name", redName || "RED TEAM NAME");
}

function initializeNames() {
  for (let i = 1; i <= 10; i++) {
    const playerName = localStorage.getItem(`player-name-${i}`);
    if (playerName) resetText(`name-${i}`, playerName);
  }
}

function initializeMatchInfo() {
  const gn = document.getElementById("gameNumber");
  const mn = document.getElementById("matchNumber");
  const rn = document.getElementById("roundName");

  const savedGn = localStorage.getItem("game-number");
  const savedMn = localStorage.getItem("match-number");
  const savedRn = localStorage.getItem("round-name");

  if (gn && savedGn) gn.textContent = savedGn;
  if (mn && savedMn) mn.textContent = savedMn;
  if (rn && savedRn) rn.textContent = savedRn;
}

window.addEventListener('DOMContentLoaded', initializeHeroNames);
window.addEventListener('DOMContentLoaded', initializeSavedTeamNames);
window.addEventListener('DOMContentLoaded', initializeNames);
window.addEventListener('DOMContentLoaded', initializeMatchInfo);

const channel = new BroadcastChannel("team_channel");
onMessage(handleIncomingMessage);

// Initial check on page load
for (let i = 0; i < 10; i++) {
  const name = localStorage.getItem(`heroPick-${i + 1}`);
  if (name) updateHeroPickSilent(i, name);
}

for (let i = 0; i < 10; i++) {
  const name = localStorage.getItem(`banPick-${i + 1}`);
  if (name) updateBanPick(i, name);
}

// ---------- Outro (before switching to heroes-display.html) ----------
// No opacity fades on purpose: OBS browser sources composite semi-transparent
// pixels onto a transparent background, which shows light panels as grey and lets
// the dark role icons behind the hero portraits bleed through mid-fade.
// Instead every element slides fully out of its (clipped) section, and the
// remaining panels are wiped away with clip-path. Uses the Web Animations API so
// it doesn't fight the existing glow / shake / float CSS animations.
let outroPlaying = false;
const OUTRO_FAILSAFE_MS = 4000;

function playOutro(done) {
  if (outroPlaying) return; // message can arrive via both BroadcastChannel and WebSocket
  outroPlaying = true;

  const EASE_OUT = "cubic-bezier(0.55, 0, 0.75, 0.2)";
  const STEP = 45; // ms between elements in a group
  let end = 0;
  const played = [];

  const run = (el, keyframes, delay, duration) => {
    played.push(el.animate(keyframes, { duration, delay, easing: EASE_OUT, fill: "forwards" }));
    end = Math.max(end, delay + duration);
  };

  // Clip each section to its own box so sliding items vanish at the edge.
  // (The name bar gets 20px extra below: names already sit ~15px under it.)
  const CLIP = {
    ".ban-section": ["inset(0 0 0 0)", "inset(0 0 100% 0)"],               // wipe up
    ".pick-section": ["inset(0 0 0 0)", "inset(100% 0 0 0)"],             // wipe down
    ".name-section": ["inset(0 0 -20px 0)", "inset(100% 0 -20px 0)"],      // wipe down
    ".progress-container": ["inset(0 0 0 0)", "inset(100% 0 0 0)"],
  };
  Object.entries(CLIP).forEach(([sel, [from]]) => {
    document.querySelectorAll(sel).forEach((el) => (el.style.clipPath = from));
  });

  // 1. Slide items out of their sections (fully, so nothing is left half-visible)
  const slides = [
    // [selector, translate to, start ms, duration ms]
    [".ban-section .ban-container", "0 -110%", 0, 400],
    [".ban-section .team-name", "0 -110%", 150, 400],
    [".ban-section .match-info", "0 -110%", 150, 400],
    // hero picks and the role icons behind them move in lockstep (same DOM order)
    [".pick-section:not(.pick-section-background) .player-pick", "0 110%", 200, 450],
    [".pick-section-background .media-container", "0 110%", 200, 450],
    [".name-section .name", "0 220%", 300, 400],
    [".name-section .gap > *", "0 220%", 300, 400],
  ];
  slides.forEach(([selector, to, start, duration]) => {
    document.querySelectorAll(selector).forEach((el, i) => {
      run(el, [{ translate: "0 0" }, { translate: to }], start + i * STEP, duration);
    });
  });

  // 2. Timer / match info column collapses upward
  document.querySelectorAll(".pick-section:not(.pick-section-background) > .gap").forEach((el) => {
    run(el, [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 0 100% 0)" }], 250, 450);
  });

  // 2b. Caster cams (js/casterCamsDisplay.js): the name bar retracts up into the
  // camera, then the camera shuts like a shutter onto its middle line.
  // Clip-path only (no opacity), and the 2nd cam trails the 1st slightly.
  document.querySelectorAll(".caster-cams:not([hidden]) .caster-cam:not([hidden])").forEach((cam, i) => {
    const offset = i * 90;
    const name = cam.querySelector(".caster-cam-name");
    const frame = cam.querySelector(".caster-cam-frame");
    if (name) run(name, [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 0 100% 0)" }], offset, 300);
    if (frame) run(frame, [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(50% 0 50% 0)" }], 220 + offset, 450);
  });

  // 2c. Top sponsor strip (js/sponsorStrip.js): its groups slide up out of the strip
  // (clipped to the strip's box), then the strip itself wipes up off the top edge.
  const strip = document.querySelector(".top-area.has-strip .top-sponsors:not([hidden])");
  if (strip) {
    strip.style.clipPath = "inset(0 0 0 0)";
    strip.querySelectorAll(".sponsor-group:not([hidden])").forEach((group, i) => {
      run(group, [{ translate: "0 0" }, { translate: "0 -110%" }], i * STEP, 400);
    });
    run(strip, [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 0 100% 0)" }], 450, 350);
  }

  // 3. Wipe away the remaining panels / bars
  Object.entries(CLIP).forEach(([sel, [from, to]]) => {
    document.querySelectorAll(sel).forEach((el) => {
      run(el, [{ clipPath: from }, { clipPath: to }], 750, 350);
    });
  });

  setTimeout(done, end + 80);

  // done() loads the next page, which ends this one. If that didn't happen (host offline,
  // navigation cancelled), put the overlay back instead of leaving it blank, and let the
  // next switch message try again.
  setTimeout(() => {
    played.forEach((a) => a.cancel());
    Object.keys(CLIP).forEach((sel) => document.querySelectorAll(sel).forEach((el) => (el.style.clipPath = "")));
    if (strip) strip.style.clipPath = "";
    outroPlaying = false;
  }, end + OUTRO_FAILSAFE_MS);
}

function clearNames() {
  for (let i = 1; i <= 10; i++) {
    resetText(`name-${i}`, `PLAYER ${i}`);
  }
}

// Clearing goes through hero.js so the slot's pending timers, glow and shimmer state
// are reset too (a pending reveal would otherwise put the hero back after the clear).
function clearPicks() {
  for (let i = 1; i <= 10; i++) {
    resetText(`hero-name-${i}`, "");
    updateHeroPick(i - 1, "");
  }
}

function clearBans() {
  for (let i = 1; i <= 10; i++) updateBanPick(i - 1, "");
}

// Series score: light up the score boxes, filling outward from the team-name side:
// blue left-to-right, red right-to-left. Stored as blue-score / red-score.
// Only the first `race` boxes show (race to 1/2/3, js/seriesRace.js).
let race = DEFAULT_RACE;
const shownWins = { blue: 0, red: 0 };

function setScore(side, value) {
  const wins = Math.max(0, parseInt(value, 10) || 0);
  shownWins[side] = wins;
  const boxes = [...document.querySelectorAll(`.${side}-score .score`)];
  if (side === "red") boxes.reverse();
  boxes.forEach((el, i) => {
    el.style.display = i < race ? "" : "none";
    el.classList.toggle("won", i < wins);
  });
}

function clearScores() {
  setScore("blue", 0);
  setScore("red", 0);
}

setScore("blue", localStorage.getItem("blue-score"));
setScore("red", localStorage.getItem("red-score"));

watchSeriesRace((value) => {
  race = value;
  setScore("blue", shownWins.blue);
  setScore("red", shownWins.red);
});

channel.onmessage = (event) => {
  const data = event.data;
  handleIncomingMessage(data);
};

const swapSlots = new Set(); // pick slots (1-10) whose next storage change is a swap

window.addEventListener('storage', (e) => {
  if (e.key === null) clearScores(); // localStorage.clear() from RESET DRAFT
  if (e.key === 'blue-score' || e.key === 'red-score') {
    setScore(e.key.split('-')[0], e.newValue);
    return;
  }

  // A swap writes "hero-swap" just before its two heroPick keys (storage events keep
  // write order), so those two pick changes render silently.
  if (e.key === 'hero-swap') {
    try {
      (JSON.parse(e.newValue || "{}").slots || []).forEach((s) => swapSlots.add(Number(s)));
    } catch (err) { /* ignore */ }
    return;
  }

  const isHeroPick = e.key && e.key.startsWith('heroPick-');
  const isBanPick = e.key && e.key.startsWith('banPick-');
  const isRoundName = e.key && e.key.startsWith('round-name');

  if (isBanPick) {
    const index = parseInt(e.key.split('-')[1]) - 1;
    updateBanPick(index, e.newValue);
    return;
  }

  if (isHeroPick) {
    const index = parseInt(e.key.split('-')[1]) - 1;
    if (swapSlots.delete(index + 1)) {
      updateHeroPickSilent(index, e.newValue || "");
    } else if (isFinalPhase()) {
      updateHeroPickSilent(index, e.newValue || "");
    } else {
      updateHeroPick(index, e.newValue, false);
    }
  }

  if (isRoundName) {
    roundName.textContent = localStorage.getItem('round-name');
  }

  if (e.key === 'game-number') {
    const gn = document.getElementById("gameNumber");
    if (gn) gn.textContent = e.newValue;
  }

  if (e.key === 'match-number') {
    const mn = document.getElementById("matchNumber");
    if (mn) mn.textContent = e.newValue;
  }
});

// ---------- Intro (on load: after another page's outro, an OBS refresh, a RESET) ----------
// The outro above in reverse: the panels wipe open (ban bar from the top, picks / names /
// progress bar from the bottom), then bans, team names and match info slide down into the
// ban bar while picks, role icons, names and scores rise into theirs, the timer column
// opens downward, the caster cams open from their middle line and the sponsor strip wipes
// down from the top edge. Slides and wipes only, no opacity (OBS greys half-transparent
// panels). Every animation is cancelled when done, so the page is back to its plain css.

const INTRO_CLIP = {
  // selector: [closed, open] (open = the outro's start state)
  ".ban-section": ["inset(0 0 100% 0)", "inset(0 0 0 0)"],
  ".pick-section": ["inset(100% 0 0 0)", "inset(0 0 0 0)"],
  ".name-section": ["inset(100% 0 -20px 0)", "inset(0 0 -20px 0)"],
  ".progress-container": ["inset(100% 0 0 0)", "inset(0 0 0 0)"],
};

// Shut the panels right away, so the finished layout never flashes before the intro starts
// (display.html's inline guard covers the moments before this script runs)
Object.entries(INTRO_CLIP).forEach(([sel, [closed]]) => {
  document.querySelectorAll(sel).forEach((el) => (el.style.clipPath = closed));
});
document.documentElement.classList.remove("intro-wait");

function playIntro() {
  if (outroPlaying) return;
  const EASE_IN = "cubic-bezier(0.2, 0.8, 0.2, 1)"; // fast start, soft landing
  const STEP = 45;
  const intro = [];
  const run = (el, keyframes, delay, duration) => {
    intro.push(el.animate(keyframes, { duration, delay, easing: EASE_IN, fill: "both" }));
  };

  // 1. Panels wipe open (they were shut above; the animation takes over from the inline style)
  Object.entries(INTRO_CLIP).forEach(([sel, [closed, open]]) => {
    document.querySelectorAll(sel).forEach((el) => {
      run(el, [{ clipPath: closed }, { clipPath: open }], 0, 380);
      el.style.clipPath = "";
    });
  });

  // 2. Items slide into their sections (same offsets the outro slides them out to)
  const slides = [
    [".ban-section .ban-container", "0 -110%", 180, 420],
    [".ban-section .team-name", "0 -110%", 120, 420],
    [".ban-section .match-info", "0 -110%", 200, 420],
    [".pick-section:not(.pick-section-background) .player-pick", "0 110%", 220, 480],
    [".pick-section-background .media-container", "0 110%", 220, 480],
    [".name-section .name", "0 220%", 380, 420],
    [".name-section .gap > *", "0 220%", 420, 420],
  ];
  slides.forEach(([selector, from, start, duration]) => {
    document.querySelectorAll(selector).forEach((el, i) => {
      run(el, [{ translate: from }, { translate: "0 0" }], start + i * STEP, duration);
    });
  });

  // 3. Timer / DRAFTING column opens downward
  document.querySelectorAll(".pick-section:not(.pick-section-background) > .gap").forEach((el) => {
    run(el, [{ clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0 0)" }], 300, 450);
  });

  // 4. Caster cams: the camera opens from its middle line, then the name bar drops out of it
  document.querySelectorAll(".caster-cams:not([hidden]) .caster-cam:not([hidden])").forEach((cam, i) => {
    const offset = 250 + i * 90;
    const frame = cam.querySelector(".caster-cam-frame");
    const name = cam.querySelector(".caster-cam-name");
    if (frame) run(frame, [{ clipPath: "inset(50% 0 50% 0)" }, { clipPath: "inset(0 0 0 0)" }], offset, 450);
    if (name) run(name, [{ clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0 0)" }], offset + 330, 300);
  });

  // 5. Top sponsor strip wipes down from the top edge, then its groups slide in
  const strip = document.querySelector(".top-area.has-strip .top-sponsors:not([hidden])");
  if (strip) {
    run(strip, [{ clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0 0)" }], 0, 350);
    strip.querySelectorAll(".sponsor-group:not([hidden])").forEach((group, i) => {
      run(group, [{ translate: "0 -110%" }, { translate: "0 0" }], 250 + i * STEP, 400);
    });
  }

  // back to the plain css once everything has landed (unless the outro took over)
  Promise.all(intro.map((a) => a.finished)).then(() => {
    if (!outroPlaying) intro.forEach((a) => a.cancel());
  }, () => {});
}

// all module scripts (cams, sponsor strip, photos) have run by DOMContentLoaded
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", playIntro);
else playIntro();


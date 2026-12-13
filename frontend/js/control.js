import { send, onMessage } from "./websocketClient.js?v=2";
// Must be the same URL everywhere: a second URL (?v=12 here, ?v=13 in a <script> tag) made the
// browser run playerPhotos.js twice, doubling every photo slider and every upload.
import { refreshPhotoThumbs } from "./playerPhotos.js?v=15";
import { heroIsTaken, rejectTakenHero } from "./draftGuard.js?v=2";
import { mountStateMirror } from "./stateMirror.js?v=4";

// Messages from the other controller (OBS dock + tablet) are saved and re-dispatched as
// storage events, so every panel here follows it (js/stateMirror.js).
mountStateMirror({ notify: "all" });

const page = document.body.getAttribute("data-page"); // to determine which page is display and controller
const channel = new BroadcastChannel("team_channel");

const switchBtn = document.getElementById("switch");
const menu = document.getElementById('customMenu');
const toggle = document.getElementById('menuToggle');
const options = menu.querySelectorAll('.menu-options div');
const matchNumberInput = document.getElementById('matchNumberInput');
const gameNumberInput = document.getElementById('gameNumberInput');
if (toggle && !toggle.dataset.placeholder) toggle.dataset.placeholder = toggle.textContent; // "Select Match"

// Round Name Dropdown
toggle.addEventListener('click', () => {
  menu.classList.toggle('active');
});

options.forEach(option => {
  option.addEventListener('click', () => {
    const selectedRound = option.textContent;
    toggle.textContent = selectedRound;
    menu.classList.remove('active');
    localStorage.setItem('round-name', selectedRound);
    channel.postMessage({ roundName: selectedRound });
    send({ roundName: selectedRound });
  });
});

document.addEventListener('click', (e) => {
  if (!menu.contains(e.target)) {
    menu.classList.remove('active');
  }
});

// Switch Function Logic
if (switchBtn) {
  switchBtn.addEventListener("click", () => {
    // 1. Team Names
    const blueTeamInput = document.getElementById("blueTeamName");
    const redTeamInput = document.getElementById("redTeamName");
    const blueTeamName = blueTeamInput?.value ?? "";
    const redTeamName = redTeamInput?.value ?? "";

    // 2. Team Logos
    const logoBlue = localStorage.getItem("logo-blue");
    const logoRed = localStorage.getItem("logo-red");

    // 3. Team Cam Links
    const teamCam1Input = document.getElementById("team-cam-link-1");
    const teamCam2Input = document.getElementById("team-cam-link-2");
    const teamCam1 = teamCam1Input?.value ?? "";
    const teamCam2 = teamCam2Input?.value ?? "";

    // 4. Individual Player Cam Links
    const cams = {};
    for (let i = 1; i <= 10; i++) {
      const camInput = document.getElementById(`cam-${i}`);
      cams[`cam-${i}`] = camInput?.value ?? "";
    }

    // 5. Player Names
    const names = {};
    for (let i = 1; i <= 10; i++) {
      const nameInput = document.getElementById(`input-name-${i}`);
      names[`input-name-${i}`] = nameInput?.value ?? "";
    }

    // 6. Player Picks
    const picks = {};
    for (let i = 1; i <= 10; i++) {
      const pickInput = document.getElementById(`pick-${i}`);
      picks[`pick-${i}`] = pickInput?.value ?? "";
    }

    // 7. Player Bans
    const bans = {};
    for (let i = 1; i <= 10; i++) {
      const banInput = document.getElementById(`ban-${i}`);
      bans[`ban-${i}`] = banInput?.value ?? "";
    }

    // --- SWAP & SAVE TO LOCALSTORAGE / UPDATE CONTROLLER UI ---

    // 1. Swap Team Names
    if (blueTeamInput && redTeamInput) {
      blueTeamInput.value = redTeamName;
      redTeamInput.value = blueTeamName;
      localStorage.setItem("blue-team-name", redTeamName);
      localStorage.setItem("red-team-name", blueTeamName);
    }

    // 2. Swap Team Logos
    if (logoRed) {
      localStorage.setItem("logo-blue", logoRed);
    } else {
      localStorage.removeItem("logo-blue");
    }
    if (logoBlue) {
      localStorage.setItem("logo-red", logoBlue);
    } else {
      localStorage.removeItem("logo-red");
    }

    // 3. Swap Team Cam Links
    if (teamCam1Input && teamCam2Input) {
      teamCam1Input.value = teamCam2;
      teamCam2Input.value = teamCam1;
      localStorage.setItem("team-cam-link-1", teamCam2);
      localStorage.setItem("team-cam-link-2", teamCam1);
    }

    // 4. Swap Individual Player Cam Links
    for (let i = 1; i <= 5; i++) {
      const camBlue = document.getElementById(`cam-${i}`);
      const camRed = document.getElementById(`cam-${i + 5}`);
      if (camBlue && camRed) {
        camBlue.value = cams[`cam-${i + 5}`];
        camRed.value = cams[`cam-${i}`];
        localStorage.setItem(`camera-link-${i}`, cams[`cam-${i + 5}`]);
        localStorage.setItem(`camera-link-${i + 5}`, cams[`cam-${i}`]);
      }
    }

    // 5. Swap Player Names
    for (let i = 1; i <= 5; i++) {
      const nameBlue = document.getElementById(`input-name-${i}`);
      const nameRed = document.getElementById(`input-name-${i + 5}`);
      if (nameBlue && nameRed) {
        nameBlue.value = names[`input-name-${i + 5}`];
        nameRed.value = names[`input-name-${i}`];
        localStorage.setItem(`player-name-${i}`, names[`input-name-${i + 5}`]);
        localStorage.setItem(`player-name-${i + 5}`, names[`input-name-${i}`]);
      }
    }

    // 6. Swap Player Picks (IDs follow draft order, not positional)
    const bluePickIds = [1, 4, 5, 8, 9];
    const redPickIds  = [2, 3, 6, 7, 10];
    for (let idx = 0; idx < 5; idx++) {
      const bId = bluePickIds[idx];
      const rId = redPickIds[idx];
      const pickBlue = document.getElementById(`pick-${bId}`);
      const pickRed = document.getElementById(`pick-${rId}`);
      if (pickBlue && pickRed) {
        pickBlue.value = picks[`pick-${rId}`];
        pickRed.value = picks[`pick-${bId}`];
        localStorage.setItem(`heroPick-${bId}`, picks[`pick-${rId}`]);
        localStorage.setItem(`heroPick-${rId}`, picks[`pick-${bId}`]);
      }
    }

    // 7. Swap Player Bans (IDs follow draft order, not positional)
    const blueBanIds = [1, 3, 5, 8, 10];
    const redBanIds  = [2, 4, 6, 7, 9];
    for (let idx = 0; idx < 5; idx++) {
      const bId = blueBanIds[idx];
      const rId = redBanIds[idx];
      const banBlue = document.getElementById(`ban-${bId}`);
      const banRed = document.getElementById(`ban-${rId}`);
      if (banBlue && banRed) {
        banBlue.value = bans[`ban-${rId}`];
        banRed.value = bans[`ban-${bId}`];
        localStorage.setItem(`banPick-${bId}`, bans[`ban-${rId}`]);
        localStorage.setItem(`banPick-${rId}`, bans[`ban-${bId}`]);
      }
    }

    // --- PREPARE SWAPPED DATA FOR BROADCAST & REMOTE SYNC ---
    const swappedPicks = {};
    const swappedNames = {};
    const swappedBans = {};

    for (let i = 1; i <= 10; i++) {
      const pickInput = document.getElementById(`pick-${i}`);
      const nameInput = document.getElementById(`input-name-${i}`);
      const banInput = document.getElementById(`ban-${i}`);
      if (pickInput) swappedPicks[`pick-${i}`] = pickInput.value;
      if (nameInput) swappedNames[`input-name-${i}`] = nameInput.value;
      if (banInput) swappedBans[`ban-${i}`] = banInput.value;
    }

    const switchPayload = {
      type: "switch",
      blueTeamName: redTeamName,
      redTeamName: blueTeamName,
      picks: swappedPicks,
      names: swappedNames,
      bans: swappedBans
    };

    // Broadcast team switch
    channel.postMessage(switchPayload);
    send(switchPayload);

    // Swap player photos (slot i <-> i + 5, same as player names) and sync them
    for (let i = 1; i <= 5; i++) {
      const photoBlue = localStorage.getItem(`player-photo-${i}`);
      const photoRed = localStorage.getItem(`player-photo-${i + 5}`);
      [[i, photoRed], [i + 5, photoBlue]].forEach(([slot, data]) => {
        if (data) localStorage.setItem(`player-photo-${slot}`, data);
        else localStorage.removeItem(`player-photo-${slot}`);
        const msg = { type: "player-photo", slot, data: data || null };
        channel.postMessage(msg);
        send(msg);
      });

      // per-player photo position follows the photo
      const offBlue = localStorage.getItem(`photo-offset-${i}`);
      const offRed = localStorage.getItem(`photo-offset-${i + 5}`);
      [[i, offRed], [i + 5, offBlue]].forEach(([slot, value]) => {
        if (value) localStorage.setItem(`photo-offset-${slot}`, value);
        else localStorage.removeItem(`photo-offset-${slot}`);
        const msg = { type: "photo-offset", slot, value: value ? +value : 0 };
        channel.postMessage(msg);
        send(msg);
      });

      // horizontal position too
      const offxBlue = localStorage.getItem(`photo-offsetx-${i}`);
      const offxRed = localStorage.getItem(`photo-offsetx-${i + 5}`);
      [[i, offxRed], [i + 5, offxBlue]].forEach(([slot, value]) => {
        if (value) localStorage.setItem(`photo-offsetx-${slot}`, value);
        else localStorage.removeItem(`photo-offsetx-${slot}`);
        const msg = { type: "photo-offset-x", slot, value: value ? +value : 0 };
        channel.postMessage(msg);
        send(msg);
      });

      // per-player photo zoom follows the photo
      const zoomBlue = localStorage.getItem(`photo-zoom-${i}`);
      const zoomRed = localStorage.getItem(`photo-zoom-${i + 5}`);
      [[i, zoomRed], [i + 5, zoomBlue]].forEach(([slot, value]) => {
        if (value) localStorage.setItem(`photo-zoom-${slot}`, value);
        else localStorage.removeItem(`photo-zoom-${slot}`);
        const msg = { type: "photo-zoom", slot, value: value ? +value : 100 };
        channel.postMessage(msg);
        send(msg);
      });
    }
    // team photo position (up/down, left/right) follows the team too
    ["photo-offset", "photo-offsetx"].forEach((prefix) => {
      const vBlue = localStorage.getItem(`${prefix}-blue`);
      const vRed = localStorage.getItem(`${prefix}-red`);
      [["blue", vRed], ["red", vBlue]].forEach(([side, value]) => {
        if (value) localStorage.setItem(`${prefix}-${side}`, value);
        else localStorage.removeItem(`${prefix}-${side}`);
        const msg = { type: prefix === "photo-offset" ? "photo-offset" : "photo-offset-x", slot: side, value: value ? +value : 0 };
        channel.postMessage(msg);
        send(msg);
      });
    });

    // team photo zoom follows the team to its new side
    const teamZoomBlue = localStorage.getItem("photo-zoom-blue");
    const teamZoomRed = localStorage.getItem("photo-zoom-red");
    [["blue", teamZoomRed], ["red", teamZoomBlue]].forEach(([side, value]) => {
      if (value) localStorage.setItem(`photo-zoom-${side}`, value);
      else localStorage.removeItem(`photo-zoom-${side}`);
      const msg = { type: "photo-zoom", slot: side, value: value ? +value : 100 };
      channel.postMessage(msg);
      send(msg);
    });

    refreshPhotoThumbs();

    // Broadcast logo updates to sync display logo changes
    channel.postMessage({ type: "logo-update", team: "blue", data: logoRed });
    channel.postMessage({ type: "logo-update", team: "red", data: logoBlue });
    send({ type: "logo-update", team: "blue", data: logoRed });
    send({ type: "logo-update", team: "red", data: logoBlue });
  });
}

// Display page switching (triggered by timer.js):
//   last phase countdown ends -> display.html goes to heroes-display.html
//   timer RESET               -> heroes-display.html goes back to display.html
//   SHOW INGAME button        -> the overlay goes to gameDisplay.html
//   SHOW CAMS button          -> the overlay goes to cams.html
//   SHOW TACTICAL / TECHNICAL PAUSE -> the overlay goes to pause.html
// (pages and rules: js/overlayChain.js)
const SWITCH_TYPES = {
  heroes: "show-heroes-display", ingame: "show-ingame-display", cams: "show-cams-display",
  "tactical-pause": "show-tactical-pause", "technical-pause": "show-technical-pause",
  summary: "show-postgame-summary", timeline: "show-postgame-timeline",
};
window.addEventListener("draft-display-switch", (e) => {
  if (e.detail?.remote) return; // the other controller already told the displays
  const msg = { type: SWITCH_TYPES[e.detail?.target] || "show-draft-display" };
  channel.postMessage(msg);
  send(msg);
});

// The other controller switched the overlay: run the same local side effects here (OBS cam
// sources and background in js/obsWebsocket/, the timer's pending final switch), without
// sending the message again. Only the OBS PC's controller can reach OBS.
const TARGET_FOR = Object.fromEntries(Object.entries(SWITCH_TYPES).map(([t, type]) => [type, t]));
TARGET_FOR["show-draft-display"] = "draft";
function followRemoteSwitch(data) {
  const target = TARGET_FOR[data?.type];
  if (target) window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target, remote: true } }));
}
channel.addEventListener("message", (e) => followRemoteSwitch(e.data));
onMessage(followRemoteSwitch);

// Final phase reached (timer.js): display shows the LOCKED IN player photos
window.addEventListener("draft-locked-in", () => {
  const msg = { type: "draft-locked-in" };
  channel.postMessage(msg);
  send(msg);
});

// Manual override buttons (same messages the timer sends)
document.getElementById("show-heroes-display")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "heroes" } }));
});
document.getElementById("show-ingame-display")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "ingame" } }));
});
document.getElementById("show-cams-display")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "cams" } }));
});
document.getElementById("show-tactical-pause")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "tactical-pause" } }));
});
document.getElementById("show-technical-pause")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "technical-pause" } }));
});
document.getElementById("show-postgame-summary")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "summary" } }));
});
document.getElementById("show-postgame-timeline")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "timeline" } }));
});
document.getElementById("show-draft-display")?.addEventListener("click", () => {
  window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "draft" } }));
});

// Reset button logic
const resetBtn = document.getElementById("reset");

if (resetBtn) {
  resetBtn.addEventListener("click", () => {
    document.querySelectorAll("input[type='text']").forEach(input => input.value = "");

    // Setup modules write their own keys back right after this (sponsors, caster cams,
    // waiting screen, series length, OBS settings): see the "reset" listeners in those files.
    localStorage.clear();
    channel.postMessage({ type: "reset" });
    send({ type: "reset" });
  });
}

// Blue Team Name
const blueInput = document.getElementById("blueTeamName");
if (blueInput) {
  blueInput.addEventListener("input", () => {
    localStorage.setItem(`blue-team-name`, blueInput.value);
    channel.postMessage({ blueTeamName: blueInput.value });
    send({ blueTeamName: blueInput.value });
  });
}

// Red Team Name
const redInput = document.getElementById("redTeamName");
if (redInput) {
  redInput.addEventListener("input", () => {
    localStorage.setItem(`red-team-name`, redInput.value);
    channel.postMessage({ redTeamName: redInput.value });
    send({ redTeamName: redInput.value });
  });
}

function suggestionActive(dropdownPrefix, slot) {
  const dropdown = document.getElementById(`${dropdownPrefix}-${slot}`);
  return !!dropdown && dropdown.style.display === "block" && !!dropdown.querySelector(".dropdown-option.active");
}

// Pick inputs
const pickInputs = [...Array(10)].map((_, i) => document.getElementById(`pick-${i + 1}`));
pickInputs.forEach((input, index) => {
  if (input) {
    input.addEventListener('keydown', (e) => {
      if (e.key === "Enter") {
        // a highlighted suggestion: js/autocomplete.js saves the full hero name instead of
        // the half-typed text (sending both blanked the slot for a moment)
        if (suggestionActive("dropdown", index + 1)) return;
        if (heroIsTaken(input.value, `heroPick-${index + 1}`)) {
          e.stopImmediatePropagation(); // keep autocomplete from picking a suggestion instead
          rejectTakenHero(input, `heroPick-${index + 1}`, input.value);
          return;
        }
        localStorage.setItem(`heroPick-${index + 1}`, input.value.trim());
        send({
          heroPick: {
            index: index + 1,
            name: input.value.trim()
          }
        })
      }
    });
  }
});

// Ban inputs
const banInputs = [...Array(10)].map((_, i) => document.getElementById(`ban-${i + 1}`));
banInputs.forEach((input, index) => {
  if (input) {
    input.addEventListener('keydown', (e) => {
      if (e.key === "Enter") {
        // a highlighted suggestion: js/autocomplete.js saves the full hero name instead of
        // the half-typed text (sending both blanked the slot for a moment)
        if (suggestionActive("dropdown-ban", index + 1)) return;
        if (heroIsTaken(input.value, `banPick-${index + 1}`)) {
          e.stopImmediatePropagation(); // keep autocomplete from picking a suggestion instead
          rejectTakenHero(input, `banPick-${index + 1}`, input.value);
          return;
        }
        localStorage.setItem(`banPick-${index + 1}`, input.value.trim());
        send({
          banPick: {
            index: index + 1,
            name: input.value.trim()
          }
        })
      }
    });
  }
});

// Name inputs
const nameInputs = [...Array(10)].map((_, i) => document.getElementById(`input-name-${i + 1}`));
nameInputs.forEach((input, index) => {
  if (input) {
    input.addEventListener("input", () => {
      channel.postMessage({ [`input-name-${index + 1}`]: input.value });
      send({ [`input-name-${index + 1}`]: input.value });
      localStorage.setItem(`player-name-${index + 1}`, input.value.trim());
    });
  }
});

// Camera link inputs
const camInputs = [...Array(10)].map((_, i) => document.getElementById(`cam-${i + 1}`));
camInputs.forEach((input, index) => {
  if (input) {
    input.addEventListener("input", () => {
      localStorage.setItem(`camera-link-${index + 1}`, input.value.trim());
    });
  }
});

// Team camera inputs
const teamCamInputs = [...Array(2)].map((_, i) => document.getElementById(`team-cam-link-${i + 1}`));
teamCamInputs.forEach((input, index) => {
  if (input) {
    input.addEventListener("input", () => {
      localStorage.setItem(`team-cam-link-${index + 1}`, input.value.trim());
    });
  }
});

// Match Info Inputs
if (gameNumberInput) {
  gameNumberInput.addEventListener("input", () => {
    localStorage.setItem("game-number", gameNumberInput.value);
    channel.postMessage({ gameNumber: gameNumberInput.value });
    send({ gameNumber: gameNumberInput.value });
  });
}

if (matchNumberInput) {
  matchNumberInput.addEventListener("input", () => {
    localStorage.setItem("match-number", matchNumberInput.value);
    channel.postMessage({ matchNumber: matchNumberInput.value });
    send({ matchNumber: matchNumberInput.value });
  });
}

// Load saved values on startup, and again when the other controller changes them
// (skipping the field being typed in here)
function setField(el, value) {
  if (el && el !== document.activeElement && el.value !== value) el.value = value;
}

function initController() {
  const blueInput = document.getElementById("blueTeamName");
  const redInput = document.getElementById("redTeamName");
  setField(blueInput, localStorage.getItem("blue-team-name") || "");
  setField(redInput, localStorage.getItem("red-team-name") || "");

  const teamCam1 = document.getElementById("team-cam-link-1");
  const teamCam2 = document.getElementById("team-cam-link-2");
  setField(teamCam1, localStorage.getItem("team-cam-link-1") || "");
  setField(teamCam2, localStorage.getItem("team-cam-link-2") || "");

  for (let i = 1; i <= 10; i++) {
    const pickInput = document.getElementById(`pick-${i}`);
    setField(pickInput, localStorage.getItem(`heroPick-${i}`) || "");

    const nameInput = document.getElementById(`input-name-${i}`);
    setField(nameInput, localStorage.getItem(`player-name-${i}`) || "");

    const camInput = document.getElementById(`cam-${i}`);
    setField(camInput, localStorage.getItem(`camera-link-${i}`) || "");

    const banInput = document.getElementById(`ban-${i}`);
    setField(banInput, localStorage.getItem(`banPick-${i}`) || "");
  }

  setField(gameNumberInput, localStorage.getItem("game-number") || "");
  setField(matchNumberInput, localStorage.getItem("match-number") || "");
  if (toggle) {
    const savedRound = localStorage.getItem("round-name");
    toggle.textContent = savedRound || toggle.dataset.placeholder || toggle.textContent;
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initController);
} else {
  initController();
}

const CONTROLLER_KEYS = /^(blue-team-name|red-team-name|team-cam-link-\d+|heroPick-\d+|banPick-\d+|player-name-\d+|camera-link-\d+|game-number|match-number|round-name)$/;
window.addEventListener("storage", (e) => {
  if (e.key === null || CONTROLLER_KEYS.test(e.key)) initController();
});

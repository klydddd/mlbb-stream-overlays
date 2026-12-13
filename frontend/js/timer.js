// timer.js — draft phase and countdown (controller TIMER CONTROL: START / RESET / NEXT PHASE).
//
// State, on all three channels:
//   localStorage "draftState"   { isRunning, currentPhase, remaining (ms), endsAt (epoch ms), runId }
//   localStorage "phase-number" "1".."18" (missing = not started)
//   message { type: "draft-phase", phase, isRunning, remaining, runId }  (BroadcastChannel + WebSocket)
// endsAt lets a display that reloads mid-phase (OBS refresh, a page switch) show the real time
// left instead of starting again at 50. Messages carry `remaining` instead, so the receiving
// machine's clock is used (js/stateMirrorCore.js turns it into a local endsAt). runId changes
// on every (re)start, so the same start arriving over several channels runs the bar once.
//
// The other controller (OBS dock + tablet) follows along: js/stateMirror.js saves the message
// and re-dispatches it as a storage event, and adoptState() below picks it up.
//
// The stats reader (backend/draft_reader.py) also moves it: {type: "draft-phase-read", phase} starts
// that phase like NEXT PHASE, on the controller that runs OBS only (the tablet follows it), never back.
import { send, onMessage } from "./websocketClient.js?v=2";
import { toast } from "./toast.js";
import { drivesObs } from "./obsWebsocket/obsClient.js?v=2";
import { draftPhaseTarget } from "./draftReadCore.js?v=2";

const startBtn = document.getElementById('startBtn');
const resetPhaseBtn = document.getElementById('resetPhase');
const nextPhaseBtn = document.getElementById('nextPhaseBtn');
const currentPhaseDisplay = document.getElementById('currentPhase');
const channel = new BroadcastChannel("team_channel");

const PHASE_MS = 50000;
const FINAL_PHASE = 18;

let draftState = { isRunning: false, currentPhase: 0, remaining: PHASE_MS, endsAt: 0, runId: null };

function msLeft(state = draftState) {
    if (!state.isRunning) return Math.max(0, state.remaining ?? PHASE_MS);
    if (state.endsAt) return Math.max(0, state.endsAt - Date.now());
    return Math.max(0, (state.timeRemaining ?? 50) * 1000); // saved by an older version
}

function render() {
    currentPhaseDisplay.textContent = draftState.currentPhase;
}

// Restore after a reload (no broadcast: nothing changed)
function loadState() {
    try {
        const saved = JSON.parse(localStorage.getItem('draftState') || "null");
        if (saved && typeof saved === "object") {
            draftState = {
                isRunning: !!saved.isRunning,
                currentPhase: Math.max(0, parseInt(saved.currentPhase, 10) || 0),
                remaining: msLeft(saved),
                endsAt: saved.isRunning ? Date.now() + msLeft(saved) : 0,
                runId: saved.runId ?? null,
            };
        }
    } catch { /* keep the defaults */ }
    render();
}

// Save and tell the displays and the other controller
function publish() {
    const remaining = msLeft();
    try {
        localStorage.setItem('draftState', JSON.stringify(draftState));
        if (draftState.currentPhase > 0) localStorage.setItem('phase-number', String(draftState.currentPhase));
        else localStorage.removeItem('phase-number');
    } catch { /* storage full: the messages still go out */ }
    const msg = {
        type: "draft-phase",
        phase: draftState.currentPhase,
        isRunning: draftState.isRunning,
        remaining,
        runId: draftState.runId,
    };
    channel.postMessage(msg);
    send(msg);
    render();
}

// Start a phase's countdown from the full 50 s
function startPhase(phase) {
    draftState = {
        isRunning: true,
        currentPhase: phase,
        remaining: PHASE_MS,
        endsAt: Date.now() + PHASE_MS,
        runId: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    };
    publish();
    scheduleFinalSwitch();
}

// ===== AUTO-ADVANCE FEATURE =====
// Phase-to-input mapping (mirrors fiveVisualPhases from activePick.js)
// Each key is the 1-indexed phase number; value is the array of controller input selectors.
const phaseInputMap = {
    1:  ["#ban-1"],
    2:  ["#ban-2"],
    3:  ["#ban-3"],
    4:  ["#ban-4"],
    5:  ["#ban-5"],
    6:  ["#ban-6"],
    7:  ["#pick-1"],
    8:  ["#pick-2", "#pick-3"],
    9:  ["#pick-4", "#pick-5"],
    10: ["#pick-6"],
    11: ["#ban-7"],
    12: ["#ban-8"],
    13: ["#ban-9"],
    14: ["#ban-10"],
    15: ["#pick-7"],
    16: ["#pick-8", "#pick-9"],
    17: ["#pick-10"],
    18: []
};

let autoAdvanceTimeout = null;

// ===== FINAL PHASE → HEROES DISPLAY =====
// When the last phase's countdown (phase 18) reaches 0, ask the display to switch
// from display.html to heroes-display.html. control.js relays the event to the
// display over BroadcastChannel + WebSocket. Only the controller that started the phase
// schedules it, so two controllers don't both switch.
let finalSwitchTimeout = null;

function cancelFinalSwitch() {
    if (finalSwitchTimeout) {
        clearTimeout(finalSwitchTimeout);
        finalSwitchTimeout = null;
    }
}

function scheduleFinalSwitch() {
    cancelFinalSwitch();
    if (draftState.currentPhase !== FINAL_PHASE || !draftState.isRunning) return;
    finalSwitchTimeout = setTimeout(() => {
        finalSwitchTimeout = null;
        window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "heroes", source: "timer" } }));
    }, msLeft());
}

// Any manual SHOW DRAFT / HEROES / INGAME / CAMS (here or on the other controller) wins over the
// pending automatic switch: otherwise SHOW INGAME during phase 18 was followed by a jump from
// the live HUD to the heroes screen when the countdown ran out.
window.addEventListener("draft-display-switch", (e) => {
    if (e.detail?.source !== "timer") cancelFinalSwitch();
});

function getPhaseInputs(phaseNum) {
    return phaseInputMap[phaseNum] || [];
}

function arePhaseInputsComplete(phaseNum) {
    const selectors = getPhaseInputs(phaseNum);
    if (selectors.length === 0) return false;
    return selectors.every(sel => {
        const el = document.querySelector(sel);
        return el && el.value.trim() !== "";
    });
}

function cancelAutoAdvance() {
    if (autoAdvanceTimeout) {
        clearTimeout(autoAdvanceTimeout);
        autoAdvanceTimeout = null;
    }
    nextPhaseBtn.classList.remove("auto-advance-ready");
}

function checkPhaseCompletion() {
    cancelAutoAdvance();
    if (draftState.currentPhase < 1 || draftState.currentPhase > 17) return;
    if (!arePhaseInputsComplete(draftState.currentPhase)) return;

    autoAdvanceTimeout = setTimeout(() => {
        nextPhaseBtn.focus();
        nextPhaseBtn.classList.add("auto-advance-ready");
    }, 3000);
}

function focusPhaseInput(phaseNum) {
    const selectors = getPhaseInputs(phaseNum);
    if (selectors.length > 0) {
        const firstEl = document.querySelector(selectors[0]);
        if (firstEl) {
            setTimeout(() => firstEl.focus(), 100);
        }
    }
}

// Attach listeners to all phase-relevant inputs.
// We listen to "input" (for typing), "change", and "blur" (with a short delay
// to catch autocomplete dropdown selections that set value programmatically).
(function setupAutoAdvanceListeners() {
    const seen = new Set();
    for (const selectors of Object.values(phaseInputMap)) {
        for (const sel of selectors) {
            if (seen.has(sel)) continue;
            seen.add(sel);
            const el = document.querySelector(sel);
            if (!el) continue;
            el.addEventListener("input", checkPhaseCompletion);
            el.addEventListener("change", checkPhaseCompletion);
            // Catch autocomplete mousedown selections: the blur fires
            // after the dropdown sets the value programmatically.
            el.addEventListener("blur", () => {
                setTimeout(checkPhaseCompletion, 200);
            });
        }
    }
})();

// ===== PHASE CONTROLS =====

// Start the draft (or restart the current phase's countdown)
startBtn.addEventListener('click', () => {
    startPhase(Math.max(1, draftState.currentPhase));
    focusPhaseInput(draftState.currentPhase);
});

// Reset the draft
resetPhaseBtn.addEventListener('click', () => {
    draftState = { isRunning: false, currentPhase: 0, remaining: PHASE_MS, endsAt: 0, runId: null };
    publish();
    cancelAutoAdvance();

    // Back to the draft overlay for the next game
    cancelFinalSwitch();
    window.dispatchEvent(new CustomEvent("draft-display-switch", { detail: { target: "draft", source: "timer" } }));
});

// RESET DRAFT (js/control.js clears localStorage first) also puts the timer back to phase 0,
// so the controller and the displays agree on where the draft is
document.getElementById("reset")?.addEventListener("click", () => {
    draftState = { isRunning: false, currentPhase: 0, remaining: PHASE_MS, endsAt: 0, runId: null };
    publish();
    cancelAutoAdvance();
    cancelFinalSwitch();
});

// Move to next phase (auto-starts the timer)
nextPhaseBtn.addEventListener('click', () => {
    if (draftState.currentPhase >= FINAL_PHASE) {
        cancelAutoAdvance();
        toast("DRAFT COMPLETED", "ok");
        return;
    }
    goToPhase(draftState.currentPhase + 1);
});

onMessage((msg) => {
    const phase = drivesObs() && draftPhaseTarget(msg, draftState.currentPhase);
    if (phase) goToPhase(phase);
});

function goToPhase(phase) {
    cancelAutoAdvance();
    startPhase(phase);

    // Entering the final phase: control.js relays this to the display, which
    // shows every player's photo as LOCKED IN for a few seconds
    if (draftState.currentPhase === FINAL_PHASE) {
        window.dispatchEvent(new CustomEvent("draft-locked-in"));
        toast("DRAFT COMPLETED · FINALIZE COMPS", "ok");
    }

    focusPhaseInput(draftState.currentPhase);
}

// The other controller moved the draft on (its message, saved by js/stateMirror.js and
// re-dispatched as a storage event), or another tab here did. Follow it without re-sending.
function adoptState() {
    let saved;
    try { saved = JSON.parse(localStorage.getItem('draftState') || "null"); } catch { return; }
    if (!saved || typeof saved !== "object") {
        draftState = { isRunning: false, currentPhase: 0, remaining: PHASE_MS, endsAt: 0, runId: null };
    } else {
        if (saved.runId && saved.runId === draftState.runId && saved.currentPhase === draftState.currentPhase
            && !!saved.isRunning === draftState.isRunning) return; // our own state coming back
        draftState = {
            isRunning: !!saved.isRunning,
            currentPhase: Math.max(0, parseInt(saved.currentPhase, 10) || 0),
            remaining: msLeft(saved),
            endsAt: saved.isRunning ? Date.now() + msLeft(saved) : 0,
            runId: saved.runId ?? null,
        };
    }
    cancelFinalSwitch(); // the controller that started this phase owns the final switch
    cancelAutoAdvance();
    render();
}

window.addEventListener("storage", (e) => {
    if (e.key === "draftState" || e.key === null) adoptState();
});

// Initialize
loadState();

// If resuming into an active phase, focus its input
if (draftState.currentPhase >= 1 && draftState.currentPhase <= 17) {
    focusPhaseInput(draftState.currentPhase);
}

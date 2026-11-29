// displayTimer.js — the draft timer on display.html (number + progress bar), driven by the
// controller's js/timer.js through localStorage "draftState". A second controller's
// "draft-phase" message is saved there by js/stateMirror.js and re-dispatched as a storage
// event, so both paths end up in updateDisplay().
//
// draftState carries endsAt (epoch ms), so a display that loads mid-phase (OBS refresh, coming
// back from the heroes screen) shows the real time left. runId changes on every (re)start;
// the bar only restarts when it does, so the same start arriving twice doesn't jump it.
//
// No per-frame JS (AUDIT_OPTIMIZATION.md #6): the progress bar runs as one Web Animation
// on transform, which the browser composites on the GPU, and the number is updated by a
// timeout lined up to each whole second.
import { secondsLeft } from "./draftPhaseCore.js";

const timerDisplay = document.getElementById('timerDisplay');
const progressFill = document.getElementById('progressFill');

const REFILL_S = 0.5; // the bar refills to full over this long when a phase starts
const PHASE_S = 50;

let isRunning = false;
let lastRun = undefined; // runId of the countdown on screen
let barAnimation = null;
let tickTimeout = null;
let endTime = 0;
let shown = null;

function showNumber(value) {
    if (value === shown) return;
    shown = value;
    timerDisplay.textContent = String(value);
    progressFill.classList.toggle('warning', value <= 10);
}

function tick() {
    const remaining = Math.max(0, (endTime - performance.now()) / 1000);
    const value = Math.ceil(remaining);
    showNumber(value);
    if (remaining <= 0 || !isRunning) {
        isRunning = false;
        return;
    }
    // wake up just after the number next drops
    tickTimeout = setTimeout(tick, (remaining - (value - 1)) * 1000 + 5);
}

// fresh: the phase just started (refill from wherever the bar is); otherwise the page joined
// a countdown already running, so the bar starts at the matching width
function startBar(duration, fresh) {
    const from = getComputedStyle(progressFill).transform;
    if (barAnimation) barAnimation.cancel();
    progressFill.style.transition = 'none';
    progressFill.style.transform = 'scaleX(0)'; // the end state, kept after the animation

    const keyframes = [];
    if (fresh) {
        keyframes.push({ transform: from === 'none' ? 'scaleX(1)' : from, easing: 'ease-out' });
        if (duration > REFILL_S) {
            keyframes.push({
                transform: `scaleX(${(duration - REFILL_S) / duration})`,
                offset: REFILL_S / duration,
                easing: 'linear',
            });
        }
    } else {
        keyframes.push({ transform: `scaleX(${Math.min(1, duration / PHASE_S)})`, easing: 'linear' });
    }
    keyframes.push({ transform: 'scaleX(0)' });
    barAnimation = progressFill.animate(keyframes, { duration: duration * 1000, fill: 'forwards' });
}

function startTimer(duration, fresh) {
    clearTimeout(tickTimeout);
    shown = null;
    isRunning = true;
    endTime = performance.now() + duration * 1000;
    startBar(duration, fresh);
    tick();
}

function stopTimer() {
    clearTimeout(tickTimeout);
    isRunning = false;
    if (barAnimation) barAnimation.pause(); // the bar freezes where it is
}

function readState() {
    try {
        return JSON.parse(localStorage.getItem('draftState') || 'null');
    } catch {
        return null;
    }
}

function updateDisplay({ onLoad = false } = {}) {
    const state = readState();
    if (!state || !state.isRunning) {
        if (isRunning) stopTimer();
        lastRun = state?.runId ?? null;
        return;
    }
    const runId = state.runId ?? `${state.currentPhase}`;
    if (runId === lastRun && isRunning) return; // same countdown, already on screen
    lastRun = runId;
    const left = secondsLeft(state, Date.now());
    // a phase that started more than a moment ago is joined, not refilled
    startTimer(left, !onLoad && left > PHASE_S - 2);
}

window.addEventListener('storage', (e) => {
    if (e.key === 'draftState' || e.key === null) updateDisplay();
});

updateDisplay({ onLoad: true });

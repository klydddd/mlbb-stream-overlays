// draftPhaseCore.js — what display.html shows for a draft phase (1-18, 0 = not started).
// Pure, so js/activePick.js can apply it from scratch on every change and on load: a reload,
// a timer RESET or a skipped phase can't leave an old slot highlighted.
// Tested by tests/draftPhaseCore.test.mjs.
//
// Each entry: [first slot, last slot, isPick, isBlue]. Must stay in step with phaseInputMap
// in js/timer.js.
export const FIVE_BAN_PHASES = [
  // BANNING PHASE 1
  [1, 1, false], [2, 2, false], [3, 3, false], [4, 4, false], [5, 5, false], [6, 6, false],
  // PICKING PHASE 1
  [1, 1, true, true], [2, 3, true, false], [4, 5, true, true], [6, 6, true, false],
  // BANNING PHASE 2
  [7, 7, false], [8, 8, false], [9, 9, false], [10, 10, false],
  // PICKING PHASE 2
  [7, 7, true, false], [8, 9, true, true], [10, 10, true, false],
  // phase 18: finalizing, nothing active
  null,
];

export const FINAL_PHASE = FIVE_BAN_PHASES.length; // 18

// -> { bans: [slot], bluePicks: [slot], redPicks: [slot], label, blueArrow, redArrow, bar }
// bar: progress bar background ("" = the stylesheet's own colour)
export function phaseVisual(phase) {
  const n = parseInt(phase, 10) || 0;
  const out = { bans: [], bluePicks: [], redPicks: [], label: "DRAFT STARTING SOON", blueArrow: 1, redArrow: 1, bar: "" };
  if (n < 1) return out;

  const step = FIVE_BAN_PHASES[n - 1];
  if (step) {
    const [first, last, isPick, isBlue] = step;
    for (let i = first; i <= last; i++) {
      if (!isPick) out.bans.push(i);
      else (isBlue ? out.bluePicks : out.redPicks).push(i);
    }
    out.label = isPick ? "PICKING" : "BANNING";
  }

  const odd = n % 2 === 1;
  if (n <= 10) {
    out.blueArrow = odd ? 1 : 0;
    out.redArrow = odd ? 0 : 1;
    out.bar = odd ? "blue" : "red";
  } else if (n < FINAL_PHASE) {
    out.blueArrow = odd ? 0 : 1;
    out.redArrow = odd ? 1 : 0;
    out.bar = odd ? "red" : "blue";
  } else {
    out.bar = "linear-gradient(90deg, blue, red)";
    out.label = "FINALIZING DRAFT";
  }
  return out;
}

// Seconds left for a saved draftState (js/timer.js), at time `now` (epoch ms).
export function secondsLeft(state, now) {
  if (!state || typeof state !== "object") return 50;
  if (!state.isRunning) return Math.max(0, (state.remaining ?? 50000) / 1000);
  if (state.endsAt) return Math.max(0, (state.endsAt - now) / 1000);
  return Math.max(0, Number(state.timeRemaining ?? 50)); // saved by an older version
}

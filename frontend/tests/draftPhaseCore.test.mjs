import { test } from "node:test";
import assert from "node:assert/strict";
import { phaseVisual, secondsLeft, FINAL_PHASE, FIVE_BAN_PHASES } from "../js/draftPhaseCore.js";

test("18 phases, the last one finalizing", () => {
  assert.equal(FINAL_PHASE, 18);
  assert.equal(FIVE_BAN_PHASES.length, 18);
  const v = phaseVisual(18);
  assert.equal(v.label, "FINALIZING DRAFT");
  assert.deepEqual([v.bans, v.bluePicks, v.redPicks], [[], [], []]);
});

test("each phase lights only its own slots", () => {
  assert.deepEqual(phaseVisual(1).bans, [1]);
  assert.equal(phaseVisual(1).label, "BANNING");
  assert.deepEqual(phaseVisual(8).redPicks, [2, 3]);
  assert.deepEqual(phaseVisual(9).bluePicks, [4, 5]);
  assert.equal(phaseVisual(9).label, "PICKING");
  assert.deepEqual(phaseVisual(16).bluePicks, [8, 9]);
  // a jump (reset mid-draft, then start) never carries an old slot along
  assert.deepEqual(phaseVisual(1).bluePicks, []);
});

test("turn arrows and bar colour follow the side", () => {
  assert.deepEqual([phaseVisual(1).blueArrow, phaseVisual(1).redArrow, phaseVisual(1).bar], [1, 0, "blue"]);
  assert.deepEqual([phaseVisual(2).blueArrow, phaseVisual(2).redArrow, phaseVisual(2).bar], [0, 1, "red"]);
  assert.deepEqual([phaseVisual(11).blueArrow, phaseVisual(11).redArrow, phaseVisual(11).bar], [0, 1, "red"]);
  assert.deepEqual([phaseVisual(0).label, phaseVisual(null).label], ["DRAFT STARTING SOON", "DRAFT STARTING SOON"]);
});

test("seconds left come from endsAt, so a reload shows the real time", () => {
  assert.equal(secondsLeft({ isRunning: true, endsAt: 31000 }, 1000), 30);
  assert.equal(secondsLeft({ isRunning: true, endsAt: 500 }, 1000), 0);
  assert.equal(secondsLeft({ isRunning: false, remaining: 12000 }, 1000), 12);
  assert.equal(secondsLeft({ isRunning: true, timeRemaining: 50 }, 1000), 50); // older saved state
});

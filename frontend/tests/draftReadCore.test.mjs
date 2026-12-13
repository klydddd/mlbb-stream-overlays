import { test } from "node:test";
import assert from "node:assert/strict";
import { draftPhaseTarget, draftReadTarget } from "../js/draftReadCore.js";

const heroes = [
  { name: "Atlas", img: "Assets/HeroPick/atlas.png" },
  { name: "Beleric", img: "Assets/HeroPick/belerick.png" },
];
const empty = () => "";

test("a read becomes the box id and hero.js name", () => {
  assert.deepEqual(draftReadTarget({ type: "draft-read", slot: "pick-4", hero: "atlas" }, heroes, empty), { id: "pick-4", name: "Atlas" });
  assert.deepEqual(draftReadTarget({ type: "draft-read", slot: "ban-10", hero: "belerick" }, heroes, empty), { id: "ban-10", name: "Beleric" });
});

test("a filled box is left alone", () => {
  assert.equal(draftReadTarget({ type: "draft-read", slot: "pick-4", hero: "atlas" }, heroes, () => "Hirara"), null);
  assert.deepEqual(draftReadTarget({ type: "draft-read", slot: "pick-4", hero: "atlas" }, heroes, () => "  "), { id: "pick-4", name: "Atlas" });
});

test("anything else is ignored", () => {
  for (const msg of [
    null,
    { type: "ai_prediction", slot: "pick-4", hero: "atlas" },
    { type: "draft-read", slot: "pick-11", hero: "atlas" },
    { type: "draft-read", slot: "input-name-1", hero: "atlas" },
    { type: "draft-read", slot: "pick-1", hero: "nobody" },
    { type: "draft-read", slot: "pick-1", hero: "../x" },
  ]) assert.equal(draftReadTarget(msg, heroes, empty), null, JSON.stringify(msg));
});

test("the bot's phase moves the controller forward only", () => {
  const msg = (phase) => ({ type: "draft-phase-read", phase });
  assert.equal(draftPhaseTarget(msg(8), 7), 8);
  assert.equal(draftPhaseTarget(msg(10), 7), 10); // a skipped phase: jump to the game's
  assert.equal(draftPhaseTarget(msg(18), 17), 18);
  assert.equal(draftPhaseTarget(msg(7), 7), null); // already there (a resend on reconnect)
  assert.equal(draftPhaseTarget(msg(3), 9), null); // never back: RESET DRAFT does that
  for (const bad of [0, 19, 2.5, "9", null]) assert.equal(draftPhaseTarget(msg(bad), 1), null, String(bad));
  assert.equal(draftPhaseTarget({ type: "draft-read", phase: 9 }, 1), null);
});

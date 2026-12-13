import { test } from "node:test";
import assert from "node:assert/strict";
import { draftReadTarget } from "../js/draftReadCore.js";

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

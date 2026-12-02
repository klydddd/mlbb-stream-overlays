import { test } from "node:test";
import assert from "node:assert/strict";
import { mirrorWrites, RESET_KEYS, draftStateFor } from "../js/stateMirrorCore.js";

const asMap = (writes) => Object.fromEntries(writes);

test("bare field messages map to the keys the controller stores", () => {
  assert.deepEqual(asMap(mirrorWrites({ heroPick: { index: 3, name: " Chou " } })), { "heroPick-3": "Chou" });
  assert.deepEqual(asMap(mirrorWrites({ banPick: { index: 10, name: "Joy" } })), { "banPick-10": "Joy" });
  assert.deepEqual(asMap(mirrorWrites({ "input-name-7": " Kairi " })), { "player-name-7": "Kairi" });
  assert.deepEqual(asMap(mirrorWrites({ blueTeamName: "ONIC", roundName: "FINALS" })),
    { "blue-team-name": "ONIC", "round-name": "FINALS" });
});

test("out-of-range slots and unknown messages write nothing", () => {
  assert.deepEqual(mirrorWrites({ heroPick: { index: 11, name: "Chou" } }), []);
  assert.deepEqual(mirrorWrites({ type: "player-photo", slot: 0, data: "x" }), []);
  assert.deepEqual(mirrorWrites({ type: "cam-layout", rects: [] }), []);
  assert.deepEqual(mirrorWrites(null), []);
});

test("defaults are stored as missing, like the controller does", () => {
  assert.deepEqual(asMap(mirrorWrites({ type: "photo-zoom", slot: 4, value: 100 })), { "photo-zoom-4": null });
  assert.deepEqual(asMap(mirrorWrites({ type: "photo-zoom", slot: "blue", value: 120 })), { "photo-zoom-blue": "120" });
  assert.deepEqual(asMap(mirrorWrites({ type: "photo-offset-x", slot: "global", value: 0 })), { "photo-offsetx-global": null });
  assert.deepEqual(asMap(mirrorWrites({ type: "casters", value: "" })), { casters: null });
  assert.deepEqual(asMap(mirrorWrites({ type: "logo-update", team: "red", data: null })), { "logo-red": null });
  assert.deepEqual(asMap(mirrorWrites({ type: "score-update", team: "blue", value: 2 })), { "blue-score": "2" });
});

test("switch and swap move picks, bans and names", () => {
  const w = asMap(mirrorWrites({
    type: "switch", blueTeamName: "B", redTeamName: "A",
    picks: { "pick-1": "Joy" }, bans: { "ban-2": "Fanny" }, names: { "input-name-6": "p" },
  }));
  assert.deepEqual(w, { "blue-team-name": "B", "red-team-name": "A", "heroPick-1": "Joy", "banPick-2": "Fanny", "player-name-6": "p" });
  assert.deepEqual(asMap(mirrorWrites({ type: "hero-swap", picks: { 1: "Chou", 4: "" } })), { "heroPick-1": "Chou", "heroPick-4": "" });
});

test("reset clears draft data but keeps event setup", () => {
  const w = asMap(mirrorWrites({ type: "reset" }));
  assert.equal(w["heroPick-1"], null);
  assert.equal(w["logo-blue"], null);
  assert.equal(w["phase-number"], null);
  for (const kept of ["sponsors", "caster-layout", "caster-link-1", "casters", "waiting-schedule", "series-race", "overlay-theme", "draft-layout", "cam-frames", "cam-frame-size"]) {
    assert.equal(kept in w, false, kept);
    assert.equal(RESET_KEYS.includes(kept), false, kept);
  }
});

test("draft phase uses this machine's clock", () => {
  const w = asMap(mirrorWrites({ type: "draft-phase", phase: 7, isRunning: true, remaining: 30000, runId: "r1" }, 1000));
  assert.equal(w["phase-number"], "7");
  assert.deepEqual(JSON.parse(w.draftState), { isRunning: true, currentPhase: 7, remaining: 30000, endsAt: 31000, runId: "r1" });
  assert.equal(asMap(mirrorWrites({ type: "draft-phase", phase: 0, isRunning: false }))["phase-number"], null);
  assert.equal(draftStateFor({ phase: 3, isRunning: false, remaining: 5000 }, 99).endsAt, 0);
});

test("caster cams keep defaults missing", () => {
  const w = asMap(mirrorWrites({
    type: "caster-cams", layout: "2", obs: false, view: { zoom: 100, mirror: true },
    casters: [{ name: "A", link: "https://vdo.ninja/?view=x", view: { zoom: 150, x: 0, y: -20, mirror: false } }, { name: "", link: "" }],
  }));
  assert.equal(w["caster-layout"], "2");
  assert.equal(w["caster-cams-obs"], null);
  assert.equal(w["caster-zoom-all"], null);
  assert.equal(w["caster-mirror-all"], "1");
  assert.equal(w["caster-zoom-1"], "150");
  assert.equal(w["caster-x-1"], null);
  assert.equal(w["caster-y-1"], "-20");
  assert.equal(w["caster-name-2"], null);
});

test("overlay theme stores light or dark only", () => {
  assert.deepEqual(asMap(mirrorWrites({ type: "overlay-theme", value: "light" })), { "overlay-theme": "light" });
  assert.deepEqual(asMap(mirrorWrites({ type: "overlay-theme", value: "dark" })), { "overlay-theme": "dark" });
  assert.deepEqual(mirrorWrites({ type: "overlay-theme", value: "neon" }), []);
  assert.deepEqual(mirrorWrites({ type: "overlay-theme-request" }), []);
});

test("draft layout stores classic or camera only", () => {
  assert.deepEqual(asMap(mirrorWrites({ type: "draft-layout", value: "camera" })), { "draft-layout": "camera" });
  assert.deepEqual(mirrorWrites({ type: "draft-layout", value: "wide" }), []);
});

test("cam frames: on/off and size, defaults stored as missing", () => {
  assert.deepEqual(mirrorWrites({ type: "cam-frames", value: "on" }), [["cam-frames", "on"]]);
  assert.deepEqual(mirrorWrites({ type: "cam-frames", value: "" }), [["cam-frames", null]]);
  assert.deepEqual(mirrorWrites({ type: "cam-frame-size", value: "560" }), [["cam-frame-size", "560"]]);
  assert.deepEqual(mirrorWrites({ type: "cam-frame-size", value: "480" }), [["cam-frame-size", null]]);
});

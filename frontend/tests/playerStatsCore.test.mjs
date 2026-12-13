import { test } from "node:test";
import assert from "node:assert/strict";
import { mergePlayers, leaderboard, formatGold, formatClock, goldLines, linePath,
  objectiveRows, summaryModel, finalLead, ROW_KEYS } from "../js/playerStatsCore.js";

test("row keys in panel order", () => {
  assert.deepEqual(ROW_KEYS, ["blue-1", "blue-2", "blue-3", "blue-4", "blue-5", "red-1", "red-2", "red-3", "red-4", "red-5"]);
});

test("mergePlayers keeps crops the message doesn't name", () => {
  let s = mergePlayers({}, { players: [{ side: "blue", row: 1, gold: 100, k: 1, d: 0, a: 2 }],
    crops: { "blue-1-portrait": "P", "blue-1-item-2": "I" } });
  s = mergePlayers(s, { players: [{ side: "blue", row: 1, gold: 300 }], crops: { "blue-1-item-2": null } });
  assert.equal(s["blue-1"].gold, 300);
  assert.equal(s["blue-1"].k, 1);
  assert.equal(s["blue-1"].portrait, "P");
  assert.equal(s["blue-1"].items[1], null);
});

test("leaderboard skips players without gold", () => {  // Review Focus 5
  const s = mergePlayers({}, { players: [
    { side: "blue", row: 1, gold: 5000 }, { side: "red", row: 2, gold: 2500 }, { side: "red", row: 3 }] });
  assert.deepEqual(leaderboard(s).map((p) => [p.key, p.pct]), [["blue-1", 100], ["red-2", 50]]);
});

test("formatting", () => {
  assert.deepEqual([950, 5130, 59830].map(formatGold), ["950", "5.1K", "59.8K"]);
  assert.deepEqual([542, 3725].map(formatClock), ["09:02", "62:05"]);
});

test("gold lines and path", () => {
  const lines = goldLines([[0, 0, 0], [60, 1000, null], [120, 2000, 1500]]);
  assert.deepEqual(lines.red, [[0, 0], [120, 1500]]);
  assert.equal(linePath([[0, 0], [120, 2000]], { width: 120, height: 100, maxClock: 120, maxGold: 2000 }), "M0 100 L120 0");
  assert.equal(linePath([], { width: 1, height: 1, maxClock: 1, maxGold: 1 }), "");
});

test("objective rows newest first, one side", () => {
  const ev = [{ clock: 300, side: "blue", kind: "tower", teamGold: 9000 },
    { clock: 400, side: "red", kind: "lord", teamGold: 12000 }, { clock: 500, side: "blue", kind: "lord", teamGold: 15000 }];
  assert.deepEqual(objectiveRows(ev, "blue").map((r) => r.clock), [500, 300]);
});

test("summaryModel returns null without final", () => {  // Review Focus 5
  assert.equal(summaryModel(null), null);
  assert.equal(summaryModel({ status: "live", final: null }), null);
  const m = summaryModel({ duration_s: 1241, final: { teams: { blue: { gold: 1 }, red: { gold: 2 } }, players: { "blue-1": { gold: 9720, k: 1, d: 2, a: 9 } } } });
  assert.equal(m.players.blue.length, 5);
  assert.equal(m.players.blue[0].gold, 9720);
  assert.equal(m.players.red[4].gold, null);
  assert.equal(m.players.blue[0].name, null);
  const named = summaryModel({ final: { players: { "red-2": { name: "Mayday" }, "red-3": { name: 5 } } } });
  assert.equal(named.players.red[1].name, "Mayday");
  assert.equal(named.players.red[2].name, null);
});

test("gold shares and final lead", () => {
  const m = summaryModel({ duration_s: 1266, final: { teams: { blue: { gold: 59800 }, red: { gold: 56900 } },
    players: { "blue-1": { gold: 13200 } } } });
  assert.equal(m.players.blue[0].share, 22);
  assert.equal(m.players.blue[1].share, null);
  assert.deepEqual(m.goldShare, { blue: 51, red: 49 });
  assert.deepEqual(finalLead({ blue: { gold: 59800 }, red: { gold: 56900 } }), { side: "blue", diff: 2900 });
  assert.equal(finalLead({ blue: { gold: 100 }, red: { gold: 100 } }), null);
});

test("timeline CSV has the bot's header and blank unknowns", async () => {
  const { timelineCsv } = await import("../js/playerStatsCore.js");
  const sample = [5, 1000, 900, 0, 1, null, 0, 0, 0, ...Array(40).fill(null)];
  sample[9] = 5130;
  const lines = timelineCsv([sample]).trim().split("\n");
  assert.equal(lines[0].split(",").length, 49);
  assert.ok(lines[0].startsWith("clock,blue_gold,red_gold,blue_kills,red_kills,blue_towers,red_towers,blue_lords,red_lords,blue-1_gold,blue-1_k"));
  assert.ok(lines[0].endsWith("red-5_d,red-5_a"));
  assert.ok(lines[1].startsWith("5,1000,900,0,1,,0,0,0,5130,,"));
});

test("cropUrl accepts only the bot's base64 image data URLs", async () => {
  const { cropUrl } = await import("../js/playerStatsCore.js");
  assert.equal(cropUrl("data:image/webp;base64,UklGRh4AAABXRUJQ+/9="), "data:image/webp;base64,UklGRh4AAABXRUJQ+/9=");
  assert.equal(cropUrl("data:image/png;base64,iVBORw0KGgo="), "data:image/png;base64,iVBORw0KGgo=");
  assert.equal(cropUrl("https://example.com/x.png"), null);
  assert.equal(cropUrl("data:image/webp;base64,AAAA');position:fixed;inset:0;background:url('https://e.com/x"), null);
  assert.equal(cropUrl("data:image/svg+xml;base64,PHN2Zz4="), null);
  assert.equal(cropUrl(null), null);
  assert.equal(cropUrl(42), null);
});

test("mergePlayers keeps each player's name (text) and name picture; leaderboard passes both on", async () => {
  const { mergePlayers, leaderboard } = await import("../js/playerStatsCore.js");
  let s = mergePlayers({}, { players: [{ side: "red", row: 2, gold: 900 }], crops: { "red-2-name": "data:image/webp;base64,AAAA" } });
  assert.equal(s["red-2"].namePic, "data:image/webp;base64,AAAA");
  assert.equal(s["red-2"].name, null); // text not read yet
  s = mergePlayers(s, { players: [{ side: "red", row: 2, gold: 950, name: "  medisina " }] });
  assert.equal(s["red-2"].name, "medisina");
  assert.equal(s["red-2"].namePic, "data:image/webp;base64,AAAA"); // kept: crops arrive only when they change
  const top = leaderboard(s)[0];
  assert.equal(top.name, "medisina");
  assert.equal(top.namePic, "data:image/webp;base64,AAAA");
  s = mergePlayers(s, { players: [{ side: "red", row: 2, gold: 960, name: 42 }], crops: { "red-2-name": null } });
  assert.equal(s["red-2"].name, "medisina"); // only strings count as names
  assert.equal(s["red-2"].namePic, null);
});

test("MOCK_TIMELINE is valid for both post-game summary and gold timeline", async () => {
  const { MOCK_TIMELINE } = await import("../js/mockPostgame.js");
  const { cropUrl } = await import("../js/playerStatsCore.js");
  const m = summaryModel(MOCK_TIMELINE);
  assert.ok(m);
  assert.equal(m.players.blue.length, 5);
  assert.equal(m.players.red.length, 5);
  for (const side of ["blue", "red"]) {
    const sumGold = m.players[side].reduce((a, p) => a + p.gold, 0);
    assert.equal(sumGold, m.teams[side].gold);
    for (const p of m.players[side]) assert.ok(cropUrl(p.portrait));
  }
  const lines = goldLines(MOCK_TIMELINE.samples);
  assert.ok(lines.blue.length >= 10 && lines.red.length >= 10);
  assert.ok(objectiveRows(MOCK_TIMELINE.events, "blue").length > 0);
  assert.ok(objectiveRows(MOCK_TIMELINE.events, "red").length > 0);
  assert.deepEqual(finalLead(MOCK_TIMELINE.final.teams), { side: "red", diff: 6500 });
});

test("summaryModel passes recognised hero and item names through", () => {
  const names = ["boots", null, "?", "malefic-gun", null, null];
  const m = summaryModel({ final: { teams: {}, players: { "blue-1": { hero: "miya", itemNames: names } } } });
  assert.equal(m.players.blue[0].hero, "miya");
  assert.deepEqual(m.players.blue[0].itemNames, names);
  assert.equal(m.players.blue[1].hero, null); // old rows: nothing recognised
  assert.deepEqual(m.players.blue[1].itemNames, Array(6).fill(null));
});

test("summaryModel drops malformed hero and item names", () => {  // Review Focus 4
  const players = { "blue-1": { hero: 7, itemNames: "x" }, "blue-2": { itemNames: ["a", "b", "c"] },
    "blue-3": { itemNames: ["a", 1, {}, null, "e", "f"] } };
  const m = summaryModel({ final: { teams: {}, players } });
  assert.equal(m.players.blue[0].hero, null);
  assert.deepEqual(m.players.blue[0].itemNames, Array(6).fill(null));
  assert.deepEqual(m.players.blue[1].itemNames, Array(6).fill(null));
  assert.deepEqual(m.players.blue[2].itemNames, ["a", null, null, null, "e", "f"]);
});

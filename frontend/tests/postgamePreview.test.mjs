import { test } from "node:test";
import assert from "node:assert/strict";
import { withPreview } from "../js/postgamePreview.js";

const row = () => ({
  id: "g1",
  final: { players: {
    "blue-1": { gold: 100, hero: "lunox", itemNames: [null, null, null, null, null, null] },
    "red-2": { gold: 200 },
  } },
});
const items = ["rapid-boots", "?", null, "oracle", null, null];

test("replaces hero and items for the previewed rows only", () => {
  const out = withPreview(row(), { "red-2": { hero: "kalea", itemNames: items } });
  assert.equal(out.final.players["red-2"].hero, "kalea");
  assert.deepEqual(out.final.players["red-2"].itemNames, items);
  assert.equal(out.final.players["red-2"].gold, 200);
  assert.equal(out.final.players["blue-1"].hero, "lunox");
});

test("adds a row the game didn't have", () => {
  const out = withPreview(row(), { "blue-5": { hero: "masha", itemNames: items } });
  assert.equal(out.final.players["blue-5"].hero, "masha");
});

test("leaves the input row untouched", () => {
  const r = row();
  withPreview(r, { "blue-1": { hero: "zetian", itemNames: items } });
  assert.equal(r.final.players["blue-1"].hero, "lunox");
});

test("ignores junk fields and keys", () => {
  const out = withPreview(row(), {
    "blue-1": { hero: 5, itemNames: ["a", "b", "c"] },
    "green-1": { hero: "masha", itemNames: items },
    "__proto__": { hero: "x", itemNames: items },
  });
  assert.equal(out.final.players["blue-1"].hero, "lunox");
  assert.deepEqual(out.final.players["blue-1"].itemNames, [null, null, null, null, null, null]);
  assert.equal(out.final.players["green-1"], undefined);
  assert.equal({}.hero, undefined);
});

test("a null hero (not sure) is previewed as unsure", () => {
  const out = withPreview(row(), { "blue-1": { hero: null, itemNames: items } });
  assert.equal(out.final.players["blue-1"].hero, null);
});

test("no recorded game: the preview alone, numbers blank", () => {
  for (const empty of [null, { id: "g2" }]) {
    const out = withPreview(empty, { "blue-1": { hero: "masha", itemNames: items } });
    assert.equal(out.final.players["blue-1"].hero, "masha");
    assert.equal(out.final.players["blue-1"].gold, undefined);
    assert.deepEqual(out.final.teams, { blue: {}, red: {} });
  }
});

test("no preview: unchanged", () => {
  assert.equal(withPreview(null, null), null);
  const noFinal = { id: "g2" };
  assert.equal(withPreview(noFinal, null), noFinal);
  const r = row();
  assert.equal(withPreview(r, null), r);
  assert.equal(withPreview(r, "junk"), r);
});

test("takes the post-match name, K/D/A, gold and duration; ignores malformed ones", () => {
  const out = withPreview(row(), {
    "red-2": { hero: "kalea", itemNames: items, name: "Mayday", k: 1, d: 5, a: 9, gold: 5709 },
    "blue-1": { hero: "lunox", itemNames: items, name: 5, k: -1, d: "2", a: 1.5, gold: null },
  }, 754);
  assert.deepEqual(["name", "k", "d", "a", "gold"].map((s) => out.final.players["red-2"][s]), ["Mayday", 1, 5, 9, 5709]);
  assert.equal(out.final.players["blue-1"].gold, 100);
  assert.equal(out.final.players["blue-1"].name, undefined);
  assert.equal(out.duration_s, 754);
  assert.equal(withPreview(row(), {}, "12:34").duration_s, undefined);
});

import { test } from "node:test";
import assert from "node:assert/strict";
import { heroSlug, itemName, findRow, gpm, kpm, postRow, safeSrc, mvpData, photoView, photoTransform } from "../js/mvpCore.js";

const crop = "data:image/webp;base64,AAAA";

test("hero names become heroPickArt slugs", () => {
  assert.equal(heroSlug("Chang'e"), "chang-e");
  assert.equal(heroSlug("X.Borg"), "x-borg");
  assert.equal(heroSlug("Yi Sun-shin"), "yi-sun-shin");
  assert.equal(heroSlug("Beleric"), "belerick");
  assert.equal(heroSlug(""), "");
});

test("item names", () => {
  assert.equal(itemName("berserker-s-fury"), "BERSERKER'S FURY");
  assert.equal(itemName("blade-of-the-heptaseas"), "BLADE OF THE HEPTASEAS");
});

test("findRow: exact name, then team tag, then pick order", () => {
  const live = { "blue-2": { name: "ONIC Kairi" }, "blue-4": { name: "kairi" }, "red-1": { name: "Kairi" } };
  assert.deepEqual(findRow(live, "blue", "Kairi", 0), { key: "blue-4", byName: true });
  assert.deepEqual(findRow({ "blue-2": { name: "ONIC Kairi" } }, "blue", "kairi", 0), { key: "blue-2", byName: true });
  assert.deepEqual(findRow(live, "blue", "Nobody", 2), { key: "blue-3", byName: false });
  assert.deepEqual(findRow({}, "red", "", 4), { key: "red-5", byName: false });
  // a 1-2 letter read is too short to match inside a name
  assert.deepEqual(findRow({ "blue-1": { name: "K" } }, "blue", "Kairi", 1), { key: "blue-2", byName: false });
});

test("gpm", () => {
  assert.equal(gpm(8930, 600), 893);
  assert.equal(gpm(8930, 0), null);
  assert.equal(gpm(null, 600), null);
});

test("kpm is (kills + assists) per minute, one decimal", () => {
  assert.equal(kpm(24, 3, 754), 2.1);
  assert.equal(kpm(0, 0, 600), 0);
  assert.equal(kpm(3, null, 600), null);
  assert.equal(kpm(3, 1, 0), null);
});

test("postRow finds the picked hero on the picked side only", () => {
  const players = { "blue-2": { hero: "chang-e", k: 5 }, "red-1": { hero: "lunox" } };
  assert.equal(postRow(players, "blue", "Chang'e").k, 5);
  assert.equal(postRow(players, "blue", "Lunox"), null);
  assert.equal(postRow(players, "blue", ""), null);
  assert.equal(postRow(undefined, "red", "Lunox"), null);
});

test("mvpData: the post-match row wins over the live row, with the game's duration", () => {
  const row = { k: 3, d: 0, a: 1, gold: 8930, items: [crop, null, null, null, null, null] };
  const post = { k: 4, d: 0, a: 2, gold: 9100, items: [crop, crop, null, null, null, null],
    itemNames: ["swift-boots", "?", null, null, null, null] };
  const d = mvpData({ name: "Kairi", hero: "Chang'e", row, clock: 600, post, recordedClock: 720 });
  assert.deepEqual([d.kills, d.assists, d.gold, d.clock, d.kpm], [4, 2, 9100, 720, 0.5]);
  assert.equal(d.items[0].name, "SWIFT BOOTS");
  assert.deepEqual(d.items[1], { src: crop, name: "" });
  assert.equal(mvpData({ row, clock: 600 }).kpm, 0.4); // no post-match read: live numbers and clock
});

test("safeSrc keeps data URLs and site PNGs only", () => {
  assert.equal(safeSrc(crop), crop);
  assert.equal(safeSrc("Assets/HeroPick/x.borg.png"), "Assets/HeroPick/x.borg.png");
  assert.equal(safeSrc("https://evil.example/a.png"), null);
  assert.equal(safeSrc(null), null);
});

test("mvpData: live row, recorded item names only for the same game", () => {
  const row = { k: 3, d: 0, a: 1, gold: 8930, items: [crop, crop, null, null, null, crop] };
  const recorded = { k: 3, d: 0, a: 1, gold: 8930, itemNames: ["swift-boots", "?", null, "nope", null, "war-axe"] };
  const d = mvpData({ name: "Kairi", photo: crop, hero: "Chang'e", row, clock: 600, recorded, recordedClock: 610 });
  assert.equal(d.hero, "Assets/HeroPick/change.png");
  assert.equal(d.clock, 600);
  assert.deepEqual(d.items, [
    { src: "Assets/icons/items/swift-boots.png", name: "SWIFT BOOTS" },
    { src: crop, name: "" }, // "?" keeps the HUD crop
    null, // read as empty
    null, // unknown slug, no crop
    null,
    { src: "Assets/icons/items/war-axe.png", name: "WAR AXE" },
  ]);
  const other = mvpData({ name: "Kairi", hero: "Nobody", row, clock: 600, recorded: { ...recorded, k: 9 } });
  assert.equal(other.hero, null);
  assert.equal(other.photo, null);
  assert.deepEqual(other.items[0], { src: crop, name: "" });
});

test("mvpData: recorded row stands in without a live row", () => {
  const recorded = { k: 1, d: 2, a: 3, gold: 5000, itemNames: ["war-axe"] };
  const d = mvpData({ name: "A", hero: "Akai", row: undefined, clock: 50, recorded, recordedClock: 700 });
  assert.equal(d.kills, 1);
  assert.equal(d.clock, 700);
  assert.equal(d.items[0].name, "WAR AXE");
});

test("photo view: clamped, defaults for missing or bad parts", () => {
  assert.deepEqual(photoView(undefined), { zoom: 100, x: 0, y: 0 });
  assert.deepEqual(photoView({ zoom: 999, x: -5000, y: "12" }), { zoom: 200, x: -700, y: 0 });
  assert.deepEqual(photoView({ zoom: NaN, x: 40, y: null }), { zoom: 100, x: 40, y: 0 });
  assert.equal(photoTransform({ zoom: 150, x: 20, y: 30 }), "translateX(-50%) translate(20px, -30px) scale(1.5)");
});

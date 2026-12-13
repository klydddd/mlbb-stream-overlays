import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { heroPick } from "../js/heroPickArt.js";
import { HERO_ICONS } from "../js/iconManifest.js";

test("a recognised hero gets its draft art and name", () => {
  assert.deepEqual(heroPick("chou"), { name: "Chou", img: "Assets/HeroPick/chou.png" });
  assert.deepEqual(heroPick("chang-e"), { name: "Chang'e", img: "Assets/HeroPick/change.png" });
  assert.deepEqual(heroPick("yu-zhong"), { name: "Yu Zhong", img: "Assets/HeroPick/yuzhong.png" });
  assert.deepEqual(heroPick("x-borg"), { name: "X.Borg", img: "Assets/HeroPick/x.borg.png" });
});

test("unsure, unknown or junk: no art", () => {
  for (const v of [null, undefined, "?", "", "not-a-hero", "../controller", 5]) assert.equal(heroPick(v), null);
});

test("every hero the reader can name has a picture on disk", () => {
  const url = new URL("../", import.meta.url);
  const missing = [...HERO_ICONS].filter((s) => !existsSync(new URL(heroPick(s).img, url)));
  assert.deepEqual(missing, []);
});

// The bot's draft-read messages (backend/draft_reader.py) carry icon slugs; js/draftReadCore.js finds the
// hero.js entry whose draft art is heroPick(slug).img and types that hero's name (hero.js spells some
// names differently from heroPickArt's display names, e.g. 'Beleric', 'Yuzhong').
test("every icon slug's draft art is a hero in hero.js", () => {
  const src = readFileSync(new URL("../js/hero.js", import.meta.url), "utf8");
  const imgs = new Set([...src.matchAll(/img:\s*'([^']+)'/g)].map((m) => m[1]));
  const missing = [...HERO_ICONS].filter((slug) => !imgs.has(heroPick(slug).img));
  assert.deepEqual(missing, []);
});

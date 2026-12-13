// The bot's draft-read messages (backend/draft_reader.py) carry icon slugs; js/draftRead.js finds the
// hero.js entry whose draft art is heroPick(slug).img and types that hero's name (hero.js spells some
// names differently from heroPickArt's display names, e.g. 'Beleric', 'Yuzhong').
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { HERO_ICONS } from "../js/iconManifest.js";
import { heroPick } from "../js/heroPickArt.js";

test("every icon slug's draft art is a hero in hero.js", () => {
  const src = readFileSync(new URL("../js/hero.js", import.meta.url), "utf8");
  const imgs = new Set([...src.matchAll(/img:\s*'([^']+)'/g)].map((m) => m[1]));
  const missing = [...HERO_ICONS].filter((slug) => !imgs.has(heroPick(slug).img));
  assert.deepEqual(missing, []);
});

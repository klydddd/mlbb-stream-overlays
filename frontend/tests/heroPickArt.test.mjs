import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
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

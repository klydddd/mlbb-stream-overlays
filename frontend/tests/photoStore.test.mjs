import { test } from "node:test";
import assert from "node:assert/strict";
import { photoKey } from "../js/photoStore.js";

test("photoKey: same photo same key, any change a new one", () => {
  const a = "data:image/webp;base64,AAAABBBB";
  assert.equal(photoKey(a), photoKey(`${a}`));
  assert.notEqual(photoKey(a), photoKey("data:image/webp;base64,AAAABBBC"));
  assert.match(photoKey(a), /^\d+-[0-9a-z]+$/);
  assert.equal(photoKey(null), photoKey(""));
});

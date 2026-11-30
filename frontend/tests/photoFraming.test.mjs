import { test } from "node:test";
import assert from "node:assert/strict";
import { framePhoto, createPhotoSettings } from "../js/photoFraming.js";

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} != ${b}`);

test("without a head the photo covers the region and stands on the name bar", () => {
  const box = framePhoto({ W: 100, FH: 200, RH: 120, w: 500, h: 1000, head: null });
  // cover: max(100/500, 120/1000) = 0.2 -> 100 x 200, bottom edge at the name bar
  near(box.width, 100);
  near(box.height, 200);
  near(box.left, 0);
  near(box.top + box.height, 200);
});

test("a head is centred with its width at half the frame", () => {
  const head = { top: 100, headW: 200, cx: 300 };
  const box = framePhoto({ W: 100, FH: 200, RH: 120, w: 600, h: 1200, head });
  const s = box.width / 600;
  near(head.headW * s, 50);                // HEAD_WIDTH 0.5 of W
  near(box.left + head.cx * s, 50);        // centred
  assert.ok(box.top + box.height >= 200);  // never lifts off the name bar
});

test("settings: zoom multiplies, offsets add up per team, reset clears", () => {
  const st = createPhotoSettings();
  const store = { "photo-zoom-global": "200", "photo-zoom-red": "150", "photo-zoom-7": "50",
    "photo-offset-global": "10", "photo-offset-blue": "20", "photo-offset-3": "30", "photo-auto-align": "off" };
  st.load((k) => store[k] ?? null);
  assert.deepEqual(st.forSlot(7), { autoAlign: false, z: 1.5, pan: 0.2, panX: 0 });
  assert.equal(st.forSlot(3).pan, 1);      // 60/50, clamped
  assert.equal(st.forSlot(3).z, 2);
  assert.equal(st.message({ type: "photo-offset-x", slot: "blue", value: -25 }), true);
  assert.equal(st.forSlot(2).panX, -0.5);
  assert.equal(st.storage("photo-zoom-blue", null), true); // removed key = default
  assert.equal(st.forSlot(2).z, 2);
  st.message({ type: "reset" });
  assert.deepEqual(st.forSlot(7), { autoAlign: false, z: 1, pan: 0, panX: 0 });
  assert.equal(st.message({ type: "logo-update" }), false);
  assert.equal(st.storage("heroPick-1", "Chou"), false);
});

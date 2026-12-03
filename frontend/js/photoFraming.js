// photoFraming.js — places a player's photo (cut-out) in a card: auto head alignment, zoom and
// pan from the controller's player photo settings. Shared by heroes-display.html
// (js/heroesDisplay.js) and the camera layout of display.html (js/draftPlayerPhotos.js).
// framePhoto and createPhotoSettings are pure (tests/photoFraming.test.mjs).

// Reads the cut-out's transparency to find the head: its top, width and centre.
// Returns natural-pixel metrics, or null when the photo isn't a cut-out.
export function measureHead(img) {
  const w = img.naturalWidth, h = img.naturalHeight;
  if (!w || !h) return null;
  const scale = Math.min(1, 256 / Math.max(w, h));
  const cw = Math.max(1, Math.round(w * scale)), ch = Math.max(1, Math.round(h * scale));
  const canvas = document.createElement("canvas");
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0, cw, ch);
  const a = ctx.getImageData(0, 0, cw, ch).data;

  // per-row opaque span
  const rows = [];
  for (let y = 0; y < ch; y++) {
    let l = -1, r = -1;
    for (let x = 0; x < cw; x++) {
      if (a[(y * cw + x) * 4 + 3] > 128) {
        if (l < 0) l = x;
        r = x;
      }
    }
    rows.push(l < 0 ? null : { l, r, width: r - l + 1 });
  }

  const top = rows.findIndex((row) => row && row.width > cw * 0.02);
  if (top < 0) return null;
  // Not a cut-out (opaque rectangle): nothing to align
  if (top === 0 && rows[0].width > cw * 0.9) return null;

  // A head is roughly round: going down from its top, the outline's width traces a
  // circle. The first row whose depth reaches ~half of its width is about the
  // head's widest point, and that width is the head's width. (Robust to long hair
  // and doesn't depend on finding the neck.)
  let headW = 0, headRow = -1;
  for (let y = top; y < ch; y++) {
    const wd = rows[y] ? rows[y].width : 0;
    if (wd > 0 && y - top >= wd * 0.55) {
      headW = wd;
      headRow = y;
      break;
    }
  }
  if (headRow < 0) return null;
  const cx = (rows[headRow].l + rows[headRow].r) / 2;

  return { w, h, top: top / scale, headW: headW / scale, cx: cx / scale };
}

// Target framing for aligned heads
const HEAD_WIDTH = 0.5;   // head width as a share of the frame width
const HEAD_TOP = 0.04;    // head top line, from the top of the photo region
const MAX_FILL = 1.6;     // tight headshots may be enlarged up to this much to reach the name bar
const PAN_RANGE = 0.25;   // POS range in auto mode, share of the photo region

// Frame W x FH (its bottom edge is the name bar), photo region = its bottom RH pixels.
// Photo w x h natural pixels, head from measureHead (null = no auto alignment).
// z = zoom factor, pan / panX = -1..1 (up/left negative). -> { width, height, left, top } px.
export function framePhoto({ W, FH, RH, w, h, head, z = 1, pan = 0, panX = 0 }) {
  const RT = FH - RH; // photo region top, inside the frame
  let s, x, y;

  if (head) {
    // Same head width and head-top line on every card, head centred horizontally
    const lineY = RT + HEAD_TOP * RH;
    let base = (HEAD_WIDTH * W) / head.headW;
    // If the photo is a tight crop that would float above the name bar, enlarge it
    // (keeping the head on the line) just enough to reach the bar, within a limit
    const reach = (FH - lineY) / (h - head.top);
    if (base < reach) base = Math.min(reach, base * MAX_FILL);
    s = base * z;
    // zoom scales around the head's centre so it stays aligned
    const headCy = head.top + head.headW * 0.6;
    const anchorY = lineY + headCy * base;
    x = W / 2 - head.cx * s;
    y = anchorY - headCy * s + pan * PAN_RANGE * RH;
  } else {
    // Cover the photo region, standing on the name bar; zoom from the centre and
    // pan only within the extra image that zooming creates.
    const s0 = Math.max(W / w, RH / h);
    const h0 = h * s0;
    s = s0 * z;
    x = (W - w * s) / 2;
    const y0 = FH - h0;
    y = z >= 1 ? y0 + (h0 - h * s) / 2 + (pan * (z - 1) * h0) / 2 : FH - h * s;
  }

  // Left / right: up to a quarter of the frame width, or the photo's side overflow if larger
  x += panX * Math.max(0.25 * W, (w * s - W) / 2);

  // Never let the photo lift off the name bar
  if (y + h * s < FH) y = FH - h * s;

  return { width: w * s, height: h * s, left: x, top: y };
}

// The controller's photo settings (js/playerPhotos.js), per player slot 1-10 (1-5 blue):
//   photo-auto-align on|off, photo-zoom-K (%), photo-offset-K / photo-offsetx-K (-50..50),
//   K = slot, or "global" / "blue" / "red". Zoom multiplies, offsets add up.
const GROUPS = ["global", "blue", "red"];
const SLOTS = Array.from({ length: 10 }, (_, i) => i + 1);
const key = (k) => (GROUPS.includes(k) ? k : parseInt(k, 10));
const team = (slot) => (slot <= 5 ? "blue" : "red");
const clamp1 = (v) => Math.max(-1, Math.min(1, v));

export function createPhotoSettings() {
  let autoAlign = true;
  const zoom = {}, offset = {}, offsetX = {};

  const setAlign = (v) => { autoAlign = v !== false && v !== "off"; };
  const setZoom = (k, v) => { zoom[key(k)] = Number.isFinite(+v) && +v > 0 ? +v : 100; };
  const setOffset = (k, v) => { offset[key(k)] = Number.isFinite(+v) ? +v : 0; };
  const setOffsetX = (k, v) => { offsetX[key(k)] = Number.isFinite(+v) ? +v : 0; };
  const resetKeys = (keys) => keys.forEach((k) => { setZoom(k, 100); setOffset(k, 0); setOffsetX(k, 0); });
  const sum = (map, slot) => (map.global ?? 0) + (map[team(slot)] ?? 0) + (map[slot] ?? 0);

  return {
    // get = (storageKey) => value | null
    load(get) {
      setAlign(get("photo-auto-align") ?? "on");
      [...GROUPS, ...SLOTS].forEach((k) => {
        setZoom(k, get(`photo-zoom-${k}`));
        setOffset(k, get(`photo-offset-${k}`));
        setOffsetX(k, get(`photo-offsetx-${k}`));
      });
    },
    // a sync message; true when it changed the framing
    message(m) {
      switch (m?.type) {
        case "photo-align": setAlign(m.value); return true;
        case "photo-zoom": setZoom(m.slot, m.value); return true;
        case "photo-offset": setOffset(m.slot, m.value); return true;
        case "photo-offset-x": setOffsetX(m.slot, m.value); return true;
        case "clear-player-photos": resetKeys(SLOTS); return true;
        case "reset": resetKeys([...GROUPS, ...SLOTS]); return true;
      }
      return false;
    },
    // a storage event; true when it changed the framing
    storage(k, v) {
      if (!k) return false;
      if (k === "photo-auto-align") { setAlign(v ?? "on"); return true; }
      if (k.startsWith("photo-offsetx-")) { setOffsetX(k.slice(14), v); return true; }
      if (k.startsWith("photo-offset-")) { setOffset(k.slice(13), v); return true; }
      if (k.startsWith("photo-zoom-")) { setZoom(k.slice(11), v); return true; }
      return false;
    },
    // framePhoto's z / pan / panX for a player slot, and whether to auto-align
    forSlot(slot) {
      const z = ((zoom.global ?? 100) / 100) * ((zoom[team(slot)] ?? 100) / 100) * ((zoom[slot] ?? 100) / 100);
      return { autoAlign, z, pan: clamp1(sum(offset, slot) / 50), panX: clamp1(sum(offsetX, slot) / 50) };
    },
  };
}

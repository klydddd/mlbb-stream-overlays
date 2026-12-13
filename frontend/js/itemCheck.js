// ITEM CHECK on gameDisplay.html (artboard "Item check"): all 10 players' portrait, KDA, gold
// and 6 items in two team columns, flush to the bottom edge between the cam frames.
// Data: `ingame-players` + `ingame-stats` (team gold) from backend/ingame_stats_bot.py, WebSocket
// only, never stored. Shown for 10 s by the controller's ITEM CHECK button
// ({type: "ingame-event", event: "item-check"}). Slides and clip-path wipes only, no opacity.
import { mergePlayers, formatGold, cropUrl } from "./playerStatsCore.js?v=6";
import { anim } from "./gameDisplayAnim.js?v=7";

const SHOW_MS = 10000;
const WIDTH = 944; // the gap between the cam frames at their default 480 px
const EASE = "ease-in-out";
const SIDES = ["blue", "red"];

// Row and header shapes (css/itemCheck.css), and the same shapes collapsed onto their bottom edge
// for the wipe: same vertex count, so clip-path interpolates.
const SHAPE = {
  blue: ["polygon(0 0, 100% 0, calc(100% - 14px) 100%, 0 100%)", "polygon(0 100%, 100% 100%, calc(100% - 14px) 100%, 0 100%)"],
  red: ["polygon(14px 0, 100% 0, 100% 100%, 0 100%)", "polygon(14px 100%, 100% 100%, 100% 100%, 0 100%)"],
};
const COLS_SHAPE = ["polygon(0 0, 100% 0, 100% 100%, 0 100%)", "polygon(0 100%, 100% 100%, 100% 100%, 0 100%)"];
const FULL_CLIP = "inset(0 0 0 0)";
const HIDE_CLIP = { blue: "inset(0 100% 0 0)", red: "inset(0 0 0 100%)" };

const known = (v) => typeof v === "number";

export function mountItemCheck(el) {
  const bar = el.querySelector(".itc-bar");
  const colsEl = el.querySelector(".itc-cols");
  const cols = {};
  for (const side of SIDES) {
    const col = el.querySelector(`.itc-col.${side}`);
    col.innerHTML = '<div class="itc-head"><span class="itc-team"></span><span class="itc-total"></span></div>'
      + ('<div class="itc-row"><span class="itc-portrait"></span><span class="itc-kda"></span><span class="itc-gold"></span>'
        + `<span class="itc-items">${"<i></i>".repeat(6)}</span></div>`).repeat(5);
    cols[side] = col;
  }
  let state = {};
  const totals = { blue: {}, red: {} };
  let shown = false;
  let timer = null;
  let run = 0;

  function render() {
    for (const side of SIDES) {
      const col = cols[side];
      col.querySelector(".itc-team").textContent = (localStorage.getItem(`${side}-team-name`) || "").trim() || side;
      col.querySelector(".itc-total").textContent = known(totals[side].gold) ? `${formatGold(totals[side].gold)} GOLD` : "";
      col.querySelectorAll(".itc-row").forEach((row, i) => {
        const p = state[`${side}-${i + 1}`] || {};
        // missing numbers stay blank, never 0
        row.querySelector(".itc-kda").textContent = known(p.k) && known(p.d) && known(p.a) ? `${p.k}/${p.d}/${p.a}` : "";
        row.querySelector(".itc-gold").textContent = formatGold(p.gold);
        row.querySelector(".itc-portrait").style.backgroundImage = cropUrl(p.portrait) ? `url("${p.portrait}")` : "";
        row.querySelectorAll(".itc-items i").forEach((slot, n) => {
          const url = cropUrl(p.items?.[n]);
          slot.classList.toggle("filled", !!url);
          slot.style.backgroundImage = url ? `url("${url}")` : "";
        });
      });
    }
  }

  // header + 5 rows of both columns, top to bottom (both columns together)
  const lines = () => [0, 1, 2, 3, 4, 5].map((i) => SIDES.map((side) => cols[side].children[i]));

  function wipe(open, duration, delayOf) {
    return lines().flatMap((pair, i) => pair.map((line) => {
      const [full, flat] = SHAPE[line.parentElement.classList.contains("red") ? "red" : "blue"];
      return anim(line, [{ clipPath: open ? flat : full }, { clipPath: open ? full : flat }],
        { duration, delay: delayOf(i), easing: EASE });
    }));
  }

  function chainContents(open) {
    for (const side of SIDES) {
      const col = cols[side];
      const hiddenClip = HIDE_CLIP[side];
      const textFrames = open ? [{ clipPath: hiddenClip }, { clipPath: FULL_CLIP }] : [{ clipPath: FULL_CLIP }, { clipPath: hiddenClip }];
      const scaleFrames = open ? [{ scale: "0" }, { scale: "1" }] : [{ scale: "1" }, { scale: "0" }];
      const opts = (duration, delay) => ({ duration, delay, easing: EASE });

      const head = col.querySelector(".itc-head");
      const headDelay = open ? 720 : 250;
      [head.querySelector(".itc-team"), head.querySelector(".itc-total")].forEach((node) => {
        anim(node, textFrames, opts(open ? 300 : 220, headDelay));
      });

      col.querySelectorAll(".itc-row").forEach((row, idx) => {
        const i = idx + 1;
        const base = open ? 560 + i * 60 : (5 - i) * 50;
        anim(row.querySelector(".itc-portrait"), scaleFrames, opts(open ? 320 : 220, open ? base + 120 : base + 60));
        anim(row.querySelector(".itc-kda"), textFrames, opts(open ? 280 : 220, open ? base + 160 : base + 60));
        anim(row.querySelector(".itc-gold"), textFrames, opts(open ? 280 : 220, open ? base + 160 : base + 60));
        const slots = row.querySelectorAll(".itc-items i");
        slots.forEach((slot, n) => {
          const itemDelay = open ? base + 200 + n * 32 : base + (slots.length - 1 - n) * 24;
          anim(slot, scaleFrames, opts(open ? 280 : 220, itemDelay));
        });
      });
    }
  }

  function hide() {
    if (!shown) return;
    shown = false;
    clearTimeout(timer);
    const mine = ++run;
    // Reverse chain (~1500 ms): inner contents leave first, then rows, then parent white backing, then bar
    chainContents(false);
    wipe(false, 280, (i) => 260 + (5 - i) * 55);
    anim(colsEl, [{ clipPath: COLS_SHAPE[0] }, { clipPath: COLS_SHAPE[1] }], { duration: 380, delay: 760, easing: EASE });
    anim(bar, [{ translate: "0 0" }, { translate: "0 340px" }], { duration: 420, delay: 1080, easing: EASE })
      .finished.then(() => { if (mine === run) el.hidden = true; }, () => {});
  }

  function show() {
    if (!SIDES.some((side) => [1, 2, 3, 4, 5].some((r) => state[`${side}-${r}`]))) return; // nothing read yet
    clearTimeout(timer);
    timer = setTimeout(hide, SHOW_MS);
    if (shown) return; // a second press only restarts the 10 s
    shown = true;
    run++;
    el.hidden = false;
    render();
    // Chain (~1500 ms): bar -> parent white container -> header & rows -> inner portraits, stats & items
    anim(bar, [{ translate: "0 340px" }, { translate: "0 0" }], { duration: 420, easing: EASE });
    anim(colsEl, [{ clipPath: COLS_SHAPE[1] }, { clipPath: COLS_SHAPE[0] }], { duration: 400, delay: 160, easing: EASE });
    wipe(true, 320, (i) => 560 + i * 60);
    chainContents(true);
  }

  function update(msg) {
    state = mergePlayers(state, msg);
    if (shown) render();
  }

  function setTotals(stats) {
    for (const side of SIDES) Object.assign(totals[side], stats?.[side] || {});
    if (shown) render();
  }

  // Wider cam frames would cover it: shrink it into the gap between them.
  function setCamWidth(px) {
    const w = Math.min(640, Math.max(320, Number(px) || 480));
    el.style.scale = String(Math.min(1, (1920 - 2 * w - 16) / WIDTH));
  }

  return { update, setTotals, setCamWidth, show };
}

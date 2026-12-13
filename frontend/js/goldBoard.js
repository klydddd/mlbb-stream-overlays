// GOLD BOARD on gameDisplay.html (artboard "Gold board"): all players sorted by gold, in the
// spawn card's spot. Data: `ingame-players` (players' gold, names, portraits) and `ingame-stats`
// (team totals for the footer) from backend/ingame_stats_bot.py, WebSocket only, never stored.
// Shown for 10 s by the controller's GOLD BOARD button ({type: "ingame-event", event: "gold-board"}).
// Moves with translate only (no opacity over the transparent page).
import { mergePlayers, leaderboard, formatGold, cropUrl } from "./playerStatsCore.js?v=5";
import { anim } from "./gameDisplayAnim.js?v=7";

const SHOW_MS = 10000;
const IN = "cubic-bezier(0.55, 0, 0.75, 0.2)";

export function mountGoldBoard(el, { onShow } = {}) {
  const rowsEl = el.querySelector(".gb-rows");
  const rowEls = new Map(); // row key -> element, kept so FLIP can move it
  let state = {};
  const totals = { blue: {}, red: {} };
  const logos = { blue: null, red: null };
  let shown = false;
  let timer = null;
  let slide = null;

  function rowFor(key) {
    if (!rowEls.has(key)) {
      const row = document.createElement("div");
      row.className = `gb-row ${key.split("-")[0]}`;
      row.innerHTML = '<span class="gb-rank"></span><span class="gb-portrait"></span>'
        + '<span class="gb-track"><span class="gb-fill"></span><span class="gb-name"></span>'
        + '<img class="gb-name-pic" alt="" hidden>'
        + '<span class="gb-gold"></span></span>';
      rowEls.set(key, row);
    }
    return rowEls.get(key);
  }

  function renderFooter() {
    for (const side of ["blue", "red"]) {
      const name = (localStorage.getItem(`${side}-team-name`) || "").trim() || side;
      el.querySelector(`.gb-total[data-side="${side}"]`).textContent = `${name} ${formatGold(totals[side].gold)}`.trim();
      const logo = logos[side] ?? (localStorage.getItem(`logo-${side}`) || "");
      const img = el.querySelector(`.gb-logo[data-side="${side}"]`);
      if (logo) img.src = logo;
      else img.removeAttribute("src");
      img.hidden = !logo;
    }
  }

  function render(animate) {
    const list = leaderboard(state);
    const before = new Map([...rowEls].map(([k, r]) => [k, r.isConnected && !r.hidden ? r.offsetTop : null]));
    rowEls.forEach((r) => { r.hidden = true; });
    list.forEach((p, i) => {
      const row = rowFor(p.key);
      row.hidden = false;
      row.querySelector(".gb-rank").textContent = i + 1;
      row.querySelector(".gb-portrait").style.backgroundImage = cropUrl(p.portrait) ? `url("${p.portrait}")` : "";
      // who is on this hero: the name read by the bot, or its picture until it can be read
      row.querySelector(".gb-name").textContent = p.name || "";
      const picEl = row.querySelector(".gb-name-pic");
      const pic = p.name ? null : cropUrl(p.namePic);
      picEl.hidden = !pic;
      if (pic && picEl.getAttribute("src") !== pic) picEl.src = pic;
      row.querySelector(".gb-fill").style.transform = `scaleX(${p.pct / 100})`;
      row.querySelector(".gb-gold").textContent = formatGold(p.gold);
      rowsEl.appendChild(row); // in sorted order
    });
    // FLIP: rows that changed place slide from where they were
    if (animate) {
      list.forEach((p) => {
        const row = rowEls.get(p.key);
        const from = before.get(p.key);
        if (from != null && from !== row.offsetTop) {
          anim(row, [{ translate: `0 ${from - row.offsetTop}px` }, { translate: "0 0" }], { duration: 300 });
        }
      });
    }
    renderFooter();
  }

  function hide() {
    if (!shown) return;
    shown = false;
    clearTimeout(timer);
    slide?.cancel();
    slide = anim(el, [{ translate: "0 0" }, { translate: "100% 0" }], { duration: 500, easing: IN });
    slide.finished.then(() => { if (!shown) el.hidden = true; }, () => { });
  }

  function show() {
    if (!leaderboard(state).length) return; // nothing read yet
    onShow?.();
    clearTimeout(timer);
    timer = setTimeout(hide, SHOW_MS);
    if (shown) return; // a second press only restarts the 10 s
    shown = true;
    el.hidden = false;
    render(false);
    slide?.cancel();
    slide = anim(el, [{ translate: "100% 0" }, { translate: "0 0" }], { duration: 500 });
  }

  function update(msg) {
    state = mergePlayers(state, msg);
    if (shown) render(true);
  }

  function setTotals(stats) {
    for (const side of ["blue", "red"]) Object.assign(totals[side], stats?.[side] || {});
    if (shown) renderFooter();
  }

  function setLogo(side, data) {
    if (side !== "blue" && side !== "red") return;
    logos[side] = data || "";
    if (shown) renderFooter();
  }

  return { update, setTotals, setLogo, show, hide };
}

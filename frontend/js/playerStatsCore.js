// Pure helpers for the player stats overlays (gold board, item check, postgame, review).
// Data comes from backend/ingame_stats_bot.py: live `ingame-players` messages and recorded
// game_timelines rows (samples [clock, blueGold, redGold, ...], events, final). Tested in
// frontend/tests/playerStatsCore.test.mjs.

const SIDES = ["blue", "red"];
const STATS = ["gold", "k", "d", "a"];
export const ROW_KEYS = SIDES.flatMap((side) => [1, 2, 3, 4, 5].map((r) => `${side}-${r}`));

const blankPlayer = (key) => {
  const [side, row] = key.split("-");
  return { side, row: Number(row), gold: null, k: null, d: null, a: null, portrait: null, name: null, namePic: null, items: Array(6).fill(null) };
};

// Merges one `ingame-players` message into the state: only the numbers and crops it names change.
export function mergePlayers(state, msg) {
  const next = { ...state };
  const entry = (key) => {
    if (!next[key] || next[key] === state[key]) next[key] = { ...(state[key] || blankPlayer(key)) };
    return next[key];
  };
  for (const p of msg?.players || []) {
    const key = `${p.side}-${p.row}`;
    if (!ROW_KEYS.includes(key)) continue;
    const e = entry(key);
    for (const s of STATS) if (typeof p[s] === "number") e[s] = p[s];
    if (typeof p.name === "string" && p.name.trim()) e.name = p.name.trim(); // read off the side list by the bot
  }
  for (const [name, url] of Object.entries(msg?.crops || {})) {
    const m = /^((?:blue|red)-[1-5])-(portrait|name|item-([1-6]))$/.exec(name);
    if (!m) continue;
    const e = entry(m[1]);
    if (m[2] === "portrait") e.portrait = url;
    else if (m[2] === "name") e.namePic = url; // the name as a picture (white letters): the fallback
    else {
      e.items = [...e.items];
      e.items[Number(m[3]) - 1] = url;
    }
  }
  return next;
}

// Players with a known gold, richest first (ties by row key); pct = share of the top gold.
export function leaderboard(state) {
  const rows = ROW_KEYS.map((key) => ({ key, p: state[key] }))
    .filter(({ p }) => typeof p?.gold === "number")
    .sort((x, y) => y.p.gold - x.p.gold || (x.key < y.key ? -1 : 1));
  const top = rows[0]?.p.gold || 0;
  return rows.map(({ key, p }) => ({ key, side: p.side, gold: p.gold, portrait: p.portrait, name: p.name ?? null, namePic: p.namePic ?? null, pct: top ? (p.gold / top) * 100 : 0 }));
}

export function formatGold(n) {
  if (typeof n !== "number") return "";
  return n < 1000 ? String(n) : `${(n / 1000).toFixed(1)}K`;
}

export function formatClock(s) {
  if (typeof s !== "number") return "";
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

// Team gold over game time from timeline samples (index 0 clock, 1 blue gold, 2 red gold).
export function goldLines(samples) {
  const line = (i) => (samples || []).filter((s) => s[i] != null).map((s) => [s[0], s[i]]);
  return { blue: line(1), red: line(2) };
}

const num = (v) => String(+v.toFixed(1));

// SVG path through [clock, gold] points; y is `height` at 0 gold and 0 at maxGold.
export function linePath(points, { width, height, maxClock, maxGold }) {
  return points.map(([c, g], i) =>
    `${i ? "L" : "M"}${num((c / maxClock) * width)} ${num(height - (g / maxGold) * height)}`).join(" ");
}

export function objectiveRows(events, side) {
  return (events || []).filter((e) => e.side === side)
    .sort((a, b) => b.clock - a.clock)
    .map(({ kind, clock, teamGold }) => ({ kind, clock, teamGold }));
}

const pct = (part, whole) => (typeof part === "number" && typeof whole === "number" && whole > 0
  ? Math.round((part / whole) * 100) : null);

// What the post-game summary shows, or null when the game has no final snapshot.
// Post-match reader names (backend/icon_match.py): slugs, null = empty slot, "?" = not recognised.
const str = (v) => (typeof v === "string" ? v : null);
const sixNames = (v) => (Array.isArray(v) && v.length === 6 ? v.map(str) : Array(6).fill(null));

export function summaryModel(row) {
  const final = row?.final;
  if (!final) return null;
  const teams = { blue: final.teams?.blue || {}, red: final.teams?.red || {} };
  const players = {};
  for (const side of SIDES) {
    players[side] = [1, 2, 3, 4, 5].map((r) => {
      const p = final.players?.[`${side}-${r}`] || {};
      const gold = p.gold ?? null;
      return { gold, k: p.k ?? null, d: p.d ?? null, a: p.a ?? null, portrait: p.portrait ?? null,
        items: p.items || Array(6).fill(null), share: pct(gold, teams[side].gold),
        hero: str(p.hero), itemNames: sixNames(p.itemNames), name: str(p.name) };
    });
  }
  const blueShare = pct(teams.blue.gold, (teams.blue.gold ?? NaN) + (teams.red.gold ?? NaN));
  const goldShare = blueShare == null ? null : { blue: blueShare, red: 100 - blueShare };
  return { duration: row.duration_s ?? final.clock ?? null, teams, players, goldShare };
}

// FINAL GOLD LEAD: who finished with more gold and by how much (null on a tie or unknown gold).
export function finalLead(teams) {
  const b = teams?.blue?.gold, r = teams?.red?.gold;
  if (typeof b !== "number" || typeof r !== "number" || b === r) return null;
  return { side: b > r ? "blue" : "red", diff: Math.abs(b - r) };
}

// The samples as CSV, same header as the bot's game_logs/*.csv (backend/game_recorder.py CSV_HEADER).
export const CSV_HEADER = ["clock", "blue_gold", "red_gold", "blue_kills", "red_kills", "blue_towers", "red_towers",
  "blue_lords", "red_lords", ...ROW_KEYS.flatMap((key) => STATS.map((s) => `${key}_${s}`))];

export function timelineCsv(samples) {
  return [CSV_HEADER, ...(samples || [])].map((r) => r.map((v) => (v == null ? "" : v)).join(",")).join("\n") + "\n";
}

// A crop as the bot sends it (backend/player_stats.py to_data_url), or null. Rows and messages can be
// written by anyone with the public key or the room code: never put any other URL into a style.
export function cropUrl(u) {
  return typeof u === "string" && /^data:image\/(webp|png|jpeg);base64,[A-Za-z0-9+/]+=*$/.test(u) ? u : null;
}

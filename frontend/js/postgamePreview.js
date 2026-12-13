// The check page's "Send to summary" preview ({type: "postgame-preview", players}), merged over the game row
// postgame.html shows. Pure and in memory only: nothing is saved. Messages come from anyone in the room,
// so only well-formed fields of known rows are taken.
const KEYS = new Set(["blue", "red"].flatMap((s) => [1, 2, 3, 4, 5].map((r) => `${s}-${r}`)));
const slot = (v) => v === null || typeof v === "string";
const count = (v) => Number.isInteger(v) && v >= 0;

// duration: the post-match table's game time in seconds (the summary's GAME TIME), if read
export function withPreview(row, players, duration) {
  if (!players || typeof players !== "object") return row;
  // no recorded game (or no final snapshot yet): the preview alone, gold / K/D/A blank
  if (!row?.final) row = { ...(row || {}), final: { players: {}, teams: { blue: {}, red: {} } } };
  const merged = { ...(row.final.players || {}) };
  for (const [key, p] of Object.entries(players)) {
    if (!KEYS.has(key) || !p || typeof p !== "object") continue;
    const next = { ...(merged[key] || {}) };
    if (slot(p.hero)) next.hero = p.hero;
    if (Array.isArray(p.itemNames) && p.itemNames.length === 6 && p.itemNames.every(slot)) next.itemNames = [...p.itemNames];
    if (typeof p.name === "string" && p.name) next.name = p.name;
    for (const s of ["k", "d", "a", "gold"]) if (count(p[s])) next[s] = p[s];
    merged[key] = next;
  }
  const out = { ...row, final: { ...row.final, players: merged } };
  if (count(duration) && duration > 0) out.duration_s = duration;
  return out;
}

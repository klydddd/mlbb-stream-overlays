// Pure helpers for the MVP screen (mvp.html) and its controller (mvp-controller.html).
// Tested in frontend/tests/mvpCore.test.mjs.
import { BLUE_PICK_SLOTS, RED_PICK_SLOTS } from "./heroStatsCore.js";
import { cropUrl } from "./playerStatsCore.js?v=7";
import { heroPick } from "./heroPickArt.js?v=1";
import { itemIcon } from "./iconManifest.js?v=1";

// controller.html keys: heroPick-N for the picks, player-name-N / player-photo-N for the players
export const PICK_SLOTS = { blue: BLUE_PICK_SLOTS, red: RED_PICK_SLOTS };
export const PLAYER_SLOTS = { blue: [1, 2, 3, 4, 5], red: [6, 7, 8, 9, 10] };

// hero.js display name -> heroPickArt slug: "Chang'e" -> "chang-e", "X.Borg" -> "x-borg"
const SPELLED = { beleric: "belerick", yuzhong: "yu-zhong" }; // hero.js names that differ from the wiki's
export function heroSlug(name) {
  const slug = String(name || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return SPELLED[slug] ?? slug;
}

// "berserker-s-fury" -> "BERSERKER'S FURY"
export const itemName = (slug) => slug.replace(/-s-/g, "'s-").replace(/-/g, " ").toUpperCase();

const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

// The chosen player's live row ("blue-1".."red-5"): the name the bot read off the HUD (exact first,
// then one inside the other, for team tags like "ONIC Kairi"), else the hero's place in the team's picks.
export function findRow(live, side, playerName, pickIndex) {
  const want = norm(playerName);
  const rows = [1, 2, 3, 4, 5].map((r) => [`${side}-${r}`, norm(live?.[`${side}-${r}`]?.name)]);
  if (want) {
    const hit = rows.find(([, got]) => got === want)
      || rows.find(([, got]) => got.length >= 3 && want.length >= 3 && (got.includes(want) || want.includes(got)));
    if (hit) return { key: hit[0], byName: true };
  }
  return { key: `${side}-${pickIndex + 1}`, byName: false };
}

// Gold per minute from the game clock in seconds; null until both are known.
export function gpm(gold, clock) {
  return typeof gold === "number" && clock > 0 ? Math.round(gold / (clock / 60)) : null;
}

// Kill potential per minute: (kills + assists) / game minutes, one decimal; null until all are known.
export function kpm(k, a, clock) {
  return typeof k === "number" && typeof a === "number" && clock > 0 ? Math.round(((k + a) / (clock / 60)) * 10) / 10 : null;
}

// The recorded game's row on `side` whose post-match hero is the picked hero (backend icon_match: the
// post-match table read), or null. That row holds the table's final K/D/A, gold and items.
export function postRow(players, side, hero) {
  const slug = heroSlug(hero);
  const key = slug && [1, 2, 3, 4, 5].map((r) => `${side}-${r}`).find((k) => players?.[k]?.hero === slug);
  return key ? players[key] : null;
}

// Player photo zoom (%) and move (px on the 1920x1080 stage; y up), set per player on the MVP
// controller: [min, max, default]. photoView clamps an untrusted value, missing parts default.
export const PHOTO_VIEW = { zoom: [50, 200, 100], x: [-700, 700, 0], y: [-500, 500, 0] };
export function photoView(v) {
  return Object.fromEntries(Object.entries(PHOTO_VIEW).map(([k, [lo, hi, d]]) => {
    const n = v?.[k];
    return [k, typeof n === "number" && Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : d];
  }));
}
// mvp.html's .photo is centred on its x with translateX(-50%) and scales from its bottom centre
export function photoTransform(v) {
  const { zoom, x, y } = photoView(v);
  return `translateX(-50%) translate(${x}px, ${-y}px) scale(${zoom / 100})`;
}

// Only pictures the page can trust as an <img src>: data URLs, or the site's own PNGs.
export const safeSrc = (u) => cropUrl(u) || (typeof u === "string" && /^Assets\/[\w/.-]+\.png$/.test(u) ? u : null);

// mvp.html's data for one player. `post` is the newest recorded game's row for this hero (postRow) and
// wins: the post-match table's numbers and items, with the game's duration (recordedClock). Without it,
// `row` is the live row (mergePlayers) and `recorded` the same row of the newest recorded game: its item
// names count only when its K/D/A match (same game), and its numbers stand in when there is no live row.
export function mvpData({ name, photo, hero, row, clock, recorded, recordedClock, post }) {
  const src = post || recorded;
  const p = post || row || recorded || {};
  const same = !!post || (!!recorded && ["k", "d", "a"].every((s) => recorded[s] === p[s]));
  const names = same && Array.isArray(src.itemNames) ? src.itemNames : [];
  const time = (row && !post ? clock : recordedClock) ?? null;
  const items = [0, 1, 2, 3, 4, 5].map((i) => {
    const slug = names[i];
    if (slug === null) return null; // the post-match read saw an empty slot
    if (slug && itemIcon(slug)) return { src: itemIcon(slug), name: itemName(slug) };
    const crop = cropUrl(p.items?.[i]);
    return crop ? { src: crop, name: "" } : null;
  });
  return {
    name: name || "",
    photo: cropUrl(photo),
    hero: heroPick(heroSlug(hero))?.img ?? null,
    kills: p.k ?? null,
    deaths: p.d ?? null,
    assists: p.a ?? null,
    gold: p.gold ?? null,
    clock: time,
    kpm: kpm(p.k, p.a, time),
    items,
  };
}

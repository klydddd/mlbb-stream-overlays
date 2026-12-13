// draftReadCore.js — which controller box a draft-read message from the stats reader fills
// (backend/draft_reader.py: {type: "draft-read", slot: "pick-4", hero: "<icon slug>"}). Pure, so it is
// tested by tests/draftReadCore.test.mjs; js/draftRead.js applies it. The message is untrusted: only
// pick-1..10 / ban-1..10 and slugs in iconManifest.js get through.
import { heroPick } from "./heroPickArt.js?v=1";

const SLOT = /^(pick|ban)-([1-9]|10)$/;

// -> { id, name } or null. heroes: hero.js's list (the name is matched by draft art, since hero.js spells
// some names differently from heroPickArt); boxValue(id) -> the box's current text: a filled box is left alone.
export function draftReadTarget(msg, heroes, boxValue) {
  if (msg?.type !== "draft-read" || !SLOT.test(msg.slot)) return null;
  const img = heroPick(msg.hero)?.img;
  const hero = img && heroes.find((h) => h.img === img);
  if (!hero || String(boxValue(msg.slot) ?? "").trim()) return null;
  return { id: msg.slot, name: hero.name };
}

// {type: "draft-phase-read", phase: 1..18}: the game's draft phase -> the phase the controller's timer
// should start, or null. Only forward (a resend or a stale read never moves it back; RESET DRAFT does).
export function draftPhaseTarget(msg, current) {
  const p = msg?.type === "draft-phase-read" ? msg.phase : null;
  return Number.isInteger(p) && p >= 1 && p <= 18 && p > current ? p : null;
}

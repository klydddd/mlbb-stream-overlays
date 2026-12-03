// stateMirrorCore.js — which localStorage writes a sync message stands for.
//
// Every page that receives controller messages over BroadcastChannel / WebSocket also saves
// them (js/stateMirror.js), so a page that loads later (OBS refresh, a page switch in the draft
// source, the other controller) rebuilds from up-to-date storage. Without it, changes made on a
// second controller (the tablet) reached the overlay on screen but were gone after the next
// page switch, because OBS's storage was only written by the dock controller.
//
// The values match what the controller modules themselves store (trimmed names, defaults
// stored as "missing", JSON for the structured keys). Pure: tested by
// tests/stateMirrorCore.test.mjs.

const SLOTS = Array.from({ length: 10 }, (_, i) => i + 1);
const PHOTO_GROUPS = ["global", "blue", "red"];

// What RESET DRAFT clears. Setup survives it: sponsors, caster cams (and the INGAME casters
// text built from them), the waiting screen, series length, overlay theme, draft layout, OBS settings.
export const RESET_KEYS = [
  "blue-team-name", "red-team-name", "round-name", "game-number", "match-number",
  "blue-score", "red-score", "logo-blue", "logo-red",
  "photo-auto-align", "draft-photo-zoom", "map-type", "ingame-cam",
  "phase-number", "draftState", "hero-swap", "team-cam-link-1", "team-cam-link-2",
  ...SLOTS.flatMap((i) => [
    `heroPick-${i}`, `banPick-${i}`, `player-name-${i}`, `player-photo-${i}`, `camera-link-${i}`,
  ]),
  ...[...SLOTS, ...PHOTO_GROUPS].flatMap((s) => [`photo-zoom-${s}`, `photo-offset-${s}`, `photo-offsetx-${s}`]),
];

const str = (v) => (v === undefined || v === null ? "" : String(v));
// a value whose default is stored as "missing"
const orNull = (v, def) => (v === undefined || v === null || v === "" || Number(v) === def ? null : String(v));
const textOrNull = (v) => (str(v) === "" ? null : str(v));
const slotOk = (s) => SLOTS.includes(Number(s));
const groupOrSlot = (s) => (PHOTO_GROUPS.includes(s) ? s : slotOk(s) ? Number(s) : null);

// Draft phase from js/timer.js. `remaining` (ms) is turned into this machine's clock, so a
// controller whose clock differs from the OBS PC's doesn't skew the countdown.
export function draftStateFor(msg, now) {
  const phase = Math.max(0, parseInt(msg.phase, 10) || 0);
  const remaining = Math.max(0, Number(msg.remaining) || 0);
  return {
    isRunning: !!msg.isRunning,
    currentPhase: phase,
    remaining,
    endsAt: msg.isRunning ? now + remaining : 0,
    runId: msg.runId ?? null,
  };
}

// -> [[key, value | null], ...]   (null = removeItem). Unknown messages give [].
export function mirrorWrites(msg, now = Date.now()) {
  if (!msg || typeof msg !== "object") return [];
  const w = [];
  const put = (k, v) => w.push([k, v]);

  switch (msg.type) {
    case "draft-phase": {
      const state = draftStateFor(msg, now);
      put("phase-number", state.currentPhase > 0 ? String(state.currentPhase) : null);
      put("draftState", JSON.stringify(state));
      return w;
    }
    case "hero-swap":
      Object.entries(msg.picks || {}).forEach(([s, name]) => { if (slotOk(s)) put(`heroPick-${s}`, str(name)); });
      return w;
    case "switch":
      if (msg.blueTeamName !== undefined) put("blue-team-name", str(msg.blueTeamName));
      if (msg.redTeamName !== undefined) put("red-team-name", str(msg.redTeamName));
      SLOTS.forEach((i) => {
        const n = msg.names?.[`input-name-${i}`];
        if (n !== undefined) put(`player-name-${i}`, str(n).trim());
        const p = msg.picks?.[`pick-${i}`];
        if (p !== undefined) put(`heroPick-${i}`, str(p));
        const b = msg.bans?.[`ban-${i}`];
        if (b !== undefined) put(`banPick-${i}`, str(b));
      });
      return w;
    case "reset":
      RESET_KEYS.forEach((k) => put(k, null));
      return w;
    case "clear-names":
      SLOTS.forEach((i) => put(`player-name-${i}`, null));
      return w;
    case "clear-picks":
      SLOTS.forEach((i) => put(`heroPick-${i}`, null));
      return w;
    case "clear-bans":
      SLOTS.forEach((i) => put(`banPick-${i}`, null));
      return w;
    case "clear-scores":
      put("blue-score", null);
      put("red-score", null);
      return w;
    case "score-update":
      if (msg.team === "blue" || msg.team === "red") put(`${msg.team}-score`, String(Math.max(0, parseInt(msg.value, 10) || 0)));
      return w;
    case "logo-update":
      if (msg.team === "blue" || msg.team === "red") put(`logo-${msg.team}`, textOrNull(msg.data));
      return w;
    case "clear-logos":
      put("logo-blue", null);
      put("logo-red", null);
      return w;
    case "player-photo":
      if (slotOk(msg.slot)) put(`player-photo-${Number(msg.slot)}`, textOrNull(msg.data));
      return w;
    case "photo-zoom": {
      const s = groupOrSlot(msg.slot);
      if (s !== null) put(`photo-zoom-${s}`, orNull(msg.value, 100));
      return w;
    }
    case "photo-offset": {
      const s = groupOrSlot(msg.slot);
      if (s !== null) put(`photo-offset-${s}`, orNull(msg.value, 0));
      return w;
    }
    case "photo-offset-x": {
      const s = groupOrSlot(msg.slot);
      if (s !== null) put(`photo-offsetx-${s}`, orNull(msg.value, 0));
      return w;
    }
    case "photo-align":
      put("photo-auto-align", msg.value === false || msg.value === "off" ? "off" : "on");
      return w;
    case "draft-photo-zoom":
      put("draft-photo-zoom", orNull(msg.value, 100));
      return w;
    case "clear-player-photos":
      SLOTS.forEach((i) => {
        put(`player-photo-${i}`, null);
        put(`photo-zoom-${i}`, null);
        put(`photo-offset-${i}`, null);
        put(`photo-offsetx-${i}`, null);
      });
      return w;
    case "casters":
    case "map-type":
    case "ingame-cam":
      put(msg.type, textOrNull(msg.value));
      return w;
    case "series-race":
      put("series-race", String(msg.value));
      return w;
    case "cam-frames":
      put("cam-frames", msg.value === "on" ? "on" : null);
      return w;
    case "cam-frame-size":
      put("cam-frame-size", orNull(msg.value, 480));
      return w;
    case "overlay-theme":
      if (msg.value === "light" || msg.value === "dark") put("overlay-theme", msg.value);
      return w;
    case "draft-layout":
      if (msg.value === "classic" || msg.value === "camera") put("draft-layout", msg.value);
      return w;
    case "sponsors":
      if (msg.sponsors && typeof msg.sponsors === "object") put("sponsors", JSON.stringify(msg.sponsors));
      if (Number(msg.interval) >= 1) put("sponsor-interval", String(msg.interval));
      return w;
    case "sponsor-draft-style":
      put("sponsor-draft-style", msg.value === "top" ? "top" : "center");
      return w;
    case "caster-cams": {
      if (msg.layout !== undefined) put("caster-layout", msg.layout === "1" || msg.layout === "2" ? msg.layout : null);
      if (msg.obs !== undefined) put("caster-cams-obs", msg.obs ? "1" : null);
      if (msg.view) {
        put("caster-zoom-all", orNull(msg.view.zoom, 100));
        put("caster-mirror-all", msg.view.mirror ? "1" : null);
      }
      (msg.casters || []).slice(0, 2).forEach((c, i) => {
        const n = i + 1;
        put(`caster-name-${n}`, textOrNull(c?.name));
        put(`caster-link-${n}`, textOrNull(c?.link));
        if (c?.view) {
          put(`caster-zoom-${n}`, orNull(c.view.zoom, 100));
          put(`caster-x-${n}`, orNull(c.view.x, 0));
          put(`caster-y-${n}`, orNull(c.view.y, 0));
          put(`caster-mirror-${n}`, c.view.mirror ? "1" : null);
        }
      });
      return w;
    }
    case "waiting-countdown": {
      const remaining = Math.max(0, Number(msg.remaining) || 0);
      put("waiting-countdown", JSON.stringify({
        running: !!msg.running, remaining, endsAt: msg.running ? now + remaining : 0,
      }));
      return w;
    }
    case "waiting-info":
      if (msg.info && typeof msg.info === "object") put("waiting-info", JSON.stringify(msg.info));
      return w;
    case "waiting-schedule":
      if (Array.isArray(msg.matches)) put("waiting-schedule", JSON.stringify(msg.matches));
      return w;
    case "waiting-logo":
      put("waiting-logo", textOrNull(msg.logo));
      return w;
  }

  if (msg.type !== undefined) return w;

  // older messages without a type: bare field objects
  if (msg.blueTeamName !== undefined) put("blue-team-name", str(msg.blueTeamName));
  if (msg.redTeamName !== undefined) put("red-team-name", str(msg.redTeamName));
  if (msg.roundName !== undefined) put("round-name", str(msg.roundName));
  if (msg.gameNumber !== undefined) put("game-number", str(msg.gameNumber));
  if (msg.matchNumber !== undefined) put("match-number", str(msg.matchNumber));
  SLOTS.forEach((i) => {
    if (msg[`input-name-${i}`] !== undefined) put(`player-name-${i}`, str(msg[`input-name-${i}`]).trim());
  });
  if (msg.heroPick && slotOk(msg.heroPick.index)) put(`heroPick-${Number(msg.heroPick.index)}`, str(msg.heroPick.name).trim());
  if (msg.banPick && slotOk(msg.banPick.index)) put(`banPick-${Number(msg.banPick.index)}`, str(msg.banPick.name).trim());
  return w;
}

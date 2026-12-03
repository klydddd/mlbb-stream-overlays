// Overlay settings picked on the controller (js/overlaySettingsController.js), same pattern as
// js/seriesRace.js. For each key below:
//   localStorage key           its value (missing = the default)
//   message { type: key, value }               (BroadcastChannel + WebSocket)
//   On connect a page sends { type: `${key}-request` }; the controller answers.
// Received values are saved by js/stateMirror.js (every overlay page mounts it), so OBS keeps
// them across reloads. Both are kept across RESET DRAFT by the controller.
import { onMessage, onOpen, send } from "./websocketClient.js?v=2";

const oneOf = (values) => (v) => (values.includes(v) ? v : values[0]); // first = default

export const SETTINGS = {
  "overlay-theme": oneOf(["dark", "light"]),     // Obsidian / Pearl, css/chrome.css
  "draft-layout": oneOf(["classic", "camera"]),  // display.html, css/display.css
};

// Calls apply(value) now and on every change.
export function watchSetting(key, apply) {
  const parse = SETTINGS[key];
  let saved = null;
  try { saved = localStorage.getItem(key); } catch { /* storage blocked */ }
  apply(parse(saved));

  const handle = (data) => { if (data?.type === key) apply(parse(data.value)); };
  new BroadcastChannel("team_channel").addEventListener("message", (e) => handle(e.data));
  onMessage(handle);
  window.addEventListener("storage", (e) => {
    // RESET DRAFT clears localStorage and the controller writes the value back right after;
    // ignoring the removal keeps the overlay from flashing the default in between
    if (e.key === key && e.newValue !== null) apply(parse(e.newValue));
  });
  onOpen(() => send({ type: `${key}-request` }));
}

// display.html layout: "classic" (full-screen draft, caster cams on top) or "camera" (a band at
// the bottom over the camera feed, js/draftPlayerPhotos.js puts the player photos in front).
// Set on <html data-layout> for css/display.css; modules that move things call onDraftLayout.
// Sync: js/overlaySettings.js.
import { watchSetting } from "./overlaySettings.js?v=1";

const listeners = [];
let current = null;

export function onDraftLayout(fn) {
  listeners.push(fn);
  if (current) fn(current);
}

watchSetting("draft-layout", (value) => {
  if (value === current) return;
  current = value;
  document.documentElement.dataset.layout = value;
  listeners.forEach((fn) => fn(value));
  document.dispatchEvent(new CustomEvent("draft-layout", { detail: value }));
});

// Controller toggles for the overlay settings in js/overlaySettings.js: every button with
// data-setting="<key>" data-value="<value>" sets that key (THEME in MATCH INFO, DRAFT LAYOUT in
// SPONSOR SLIDESHOW). All copies stay in step, and the other controller follows.
import { send, onMessage } from "./websocketClient.js?v=2";
import { SETTINGS } from "./overlaySettings.js?v=1";

const channel = new BroadcastChannel("team_channel");
const values = {};
for (const key of Object.keys(SETTINGS)) values[key] = SETTINGS[key](localStorage.getItem(key));

function render() {
  document.querySelectorAll("[data-setting]").forEach((btn) => {
    btn.setAttribute("aria-pressed", String(values[btn.dataset.setting] === btn.dataset.value));
  });
}

function set(key, value) {
  values[key] = SETTINGS[key](value);
  localStorage.setItem(key, values[key]);
  const msg = { type: key, value: values[key] };
  channel.postMessage(msg);
  send(msg);
  render();
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-setting]");
  if (btn && SETTINGS[btn.dataset.setting]) set(btn.dataset.setting, btn.dataset.value);
});

// RESET DRAFT clears all of localStorage (control.js runs first); these are event setup, keep them.
document.getElementById("reset")?.addEventListener("click", () => {
  for (const key of Object.keys(SETTINGS)) set(key, values[key]);
});

// the other controller (same browser, or the tablet via js/stateMirror.js)
window.addEventListener("storage", (e) => {
  if (SETTINGS[e.key] && e.newValue !== null) {
    values[e.key] = SETTINGS[e.key](e.newValue);
    render();
  }
});

// an overlay that just loaded (OBS reload, another PC) asks for the current value
onMessage((data) => {
  const key = typeof data?.type === "string" && data.type.endsWith("-request") ? data.type.slice(0, -8) : "";
  if (SETTINGS[key]) send({ type: key, value: values[key] });
});

render();

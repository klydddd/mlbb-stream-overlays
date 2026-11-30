// Overlay theme, Pearl ("light") or Obsidian ("dark", the default), set on <html data-theme>
// for css/chrome.css. Loaded as a plain module on every overlay page. Sync: js/overlaySettings.js.
import { watchSetting } from "./overlaySettings.js?v=1";

watchSetting("overlay-theme", (value) => { document.documentElement.dataset.theme = value; });

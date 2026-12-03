// stateMirror.js — saves every controller message this page receives (BroadcastChannel +
// WebSocket) into localStorage, using the mapping in js/stateMirrorCore.js.
//
// Why: the overlays rebuild from their own storage when they load, and with two controllers
// (OBS dock + tablet) only the dock wrote to OBS's storage. Tablet changes showed live but were
// lost on the next page switch or OBS refresh. Now every page keeps storage current.
//
// mountStateMirror({ notify }):
//   notify = "all"  re-dispatch each changed key as a `storage` event on this page, so the
//                   page's existing storage listeners update it (controllers: the inputs follow
//                   the other controller).
//   notify = [keys] only for those keys (overlays already render the message itself; they
//                   only need it for state they don't get any other way, like the draft phase).
// Only keys whose value really changed are written or re-dispatched, so the same message
// arriving over storage, BroadcastChannel and WebSocket does nothing extra.
import { onMessage } from "./websocketClient.js?v=2";
import { mirrorWrites } from "./stateMirrorCore.js?v=3";

let mounted = false;

export function mountStateMirror({ notify = [] } = {}) {
  if (mounted) return;
  mounted = true;
  const shouldNotify = (key) => notify === "all" || (Array.isArray(notify) && notify.includes(key));

  function apply(msg) {
    for (const [key, value] of mirrorWrites(msg)) {
      let oldValue;
      try {
        oldValue = localStorage.getItem(key);
        if (oldValue === value) continue;
        if (value === null) localStorage.removeItem(key);
        else localStorage.setItem(key, value);
      } catch {
        continue; // storage full or blocked: the page still shows it live
      }
      if (shouldNotify(key)) {
        window.dispatchEvent(new StorageEvent("storage", {
          key, oldValue, newValue: value, storageArea: localStorage, url: location.href,
        }));
      }
    }
  }

  new BroadcastChannel("team_channel").addEventListener("message", (e) => apply(e.data));
  onMessage(apply);
}

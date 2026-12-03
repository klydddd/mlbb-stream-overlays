// keepOnReset.js — setup data that RESET DRAFT must not wipe.
// RESET DRAFT (js/control.js) clears all of localStorage to start the next draft clean. Setup
// that belongs to the whole event (sponsor logos, caster cams, ...) is snapshotted just before
// that (a capture listener on the button runs before control.js's) and written back right after.
// keepOnReset(test, onRestored): test(key) -> keep it?  onRestored() re-renders the panel.
export function keepOnReset(test, onRestored) {
  const btn = document.getElementById("reset");
  if (!btn) return;
  let snapshot = [];
  btn.addEventListener("click", () => {
    snapshot = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key !== null && test(key)) snapshot.push([key, localStorage.getItem(key)]);
    }
  }, { capture: true });
  // on document: the click reaches it after every listener on the button itself, including
  // control.js's clear, whatever order the modules loaded in
  document.addEventListener("click", (e) => {
    if (e.target !== btn && !btn.contains(e.target)) return;
    snapshot.forEach(([key, value]) => {
      try { localStorage.setItem(key, value); } catch { /* full: nothing else to do */ }
    });
    onRestored?.();
  });
}

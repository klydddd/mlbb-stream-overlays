// toast.js — short status message at the bottom of the controller (css/controller.css
// .stats-toast). Replaces alert(): a modal alert freezes the whole page, and in an OBS dock
// that also stops the timer's scheduled switches until someone clicks OK.
// kind: "warn" (stays 6 s) or "ok" (2.5 s).
let el = null;
let timer = null;

export function toast(text, kind = "warn") {
  if (!el) {
    el = document.createElement("div");
    el.id = "controller-toast";
    el.setAttribute("role", "status");
    document.body.appendChild(el);
  }
  el.textContent = text;
  el.className = `stats-toast ${kind}`;
  void el.offsetWidth; // restart the slide-in when a new toast replaces a showing one
  el.classList.add("show");
  clearTimeout(timer);
  timer = setTimeout(() => el.classList.remove("show"), kind === "warn" ? 6000 : 2500);
}

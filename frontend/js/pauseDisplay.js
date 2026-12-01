// pauseDisplay.js — drives pause.html (TACTICAL / TECHNICAL PAUSE screen).
// The kind comes from the URL hash (#tactical | #technical), which js/overlayChain.js sets
// from the switch message. A pause switch while this page is up swaps the text in place
// (no reload); any other switch plays the outro and leaves (draft source only).
import { onMessage } from "./websocketClient.js?v=2";
import { followSwitch } from "./overlayChain.js?v=3";
import { mountStateMirror } from "./stateMirror.js?v=2";

// keep this page's storage current with what arrives live (js/stateMirror.js)
mountStateMirror();

const KINDS = {
  tactical: { title: "TACTICAL PAUSE", sub: "THE GAME WILL RESUME SHORTLY" },
  technical: { title: "TECHNICAL PAUSE", sub: "PLEASE STAND BY" },
};
const KIND_FOR = { "show-tactical-pause": "tactical", "show-technical-pause": "technical" };

const $ = (id) => document.getElementById(id);
const stage = $("stage");

function fitStage() {
  const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
  stage.style.transform = `scale(${scale})`;
}
window.addEventListener("resize", fitStage);
fitStage();

const EASE_IN = "cubic-bezier(0.4, 0, 1, 1)";
const EASE_OUT = "cubic-bezier(0.2, 0.8, 0.2, 1)";
let kind = KINDS[location.hash.slice(1)] ? location.hash.slice(1) : "tactical";

function render() {
  $("pause-title").textContent = KINDS[kind].title;
  $("pause-sub").textContent = KINDS[kind].sub;
}
render();

// swipe the two lines up out of their clip, change the text, swipe them back in
function setKind(next) {
  if (next === kind) return;
  kind = next;
  history.replaceState(null, "", "#" + kind); // a reload keeps the kind
  const lines = [$("pause-title"), $("pause-sub")];
  const outs = lines.map((el, i) => {
    el.getAnimations().forEach((a) => a.cancel());
    return el.animate([{ transform: "none" }, { transform: "translateY(-110%)" }],
      { duration: 240, delay: i * 40, easing: EASE_IN, fill: "forwards" });
  });
  Promise.all(outs.map((a) => a.finished)).then(() => {
    render();
    lines.forEach((el, i) => {
      el.getAnimations().forEach((a) => a.cancel());
      el.animate([{ transform: "translateY(110%)" }, { transform: "none" }],
        { duration: 380, delay: i * 40, easing: EASE_OUT, fill: "both" });
    });
  });
}

// intro in reverse: text drops out of its lines, then the panel wipes shut to the middle
let leaving = false;
function playOutro(done) {
  if (leaving) return; // the same message arrives over BroadcastChannel and WebSocket
  leaving = true;
  const run = (el, keyframes, delay, duration) => {
    el.getAnimations().forEach((a) => a.cancel());
    return el.animate(keyframes, { duration, delay, easing: EASE_IN, fill: "forwards" });
  };
  [$("pause-sub"), $("pause-title")].forEach((el, i) =>
    run(el, [{ transform: "none" }, { transform: "translateY(110%)" }], i * 60, 260));
  run(document.querySelector(".pause-logo"), [{ transform: "none" }, { transform: "translateY(-160%)" }], 60, 300);
  run($("pause-card"), [{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 50% 0 50%)" }], 260, 340)
    .finished.then(() => setTimeout(done, 60));
}

function handleMessage(data) {
  const next = KIND_FOR[data?.type];
  if (next) setKind(next);
  else followSwitch(data?.type, "pause.html", playOutro);
}

const channel = new BroadcastChannel("team_channel");
channel.addEventListener("message", (e) => handleMessage(e.data));
onMessage(handleMessage);

// MVP screen (mvp.html), set by mvp-controller.html ({type: "mvp", data}, BroadcastChannel +
// WebSocket). The last one is kept (localStorage "mvp", its photo in IndexedDB: in OBS that
// localStorage is shared with the controller dock and a full-size photo is ~1 MB) so an OBS reload keeps it, and on connect
// the page sends { type: "mvp-request" } (the MVP controller answers with what it last sent).
// While the operator drags the photo zoom/move sliders only {type: "mvp-photo-view", view} comes.
import { send, onMessage, onOpen } from "./websocketClient.js?v=2";
import { gpm, safeSrc, photoTransform } from "./mvpCore.js?v=3";
import { getPhoto, setPhoto, SHOWN_KEY } from "./photoStore.js?v=1";

const $ = (id) => document.getElementById(id);
const stage = $("stage");
const NAME_WIDTH = 990; // box, so the ink (minus Anton's side bearings) spans 108..1070 like the sample

function fitStage() {
  const scale = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
  stage.style.transform = `scale(${scale})`;
}
window.addEventListener("resize", fitStage);
fitStage();

function fitName(el) {
  el.style.transform = "none";
  el.style.transform = el.offsetWidth ? `scaleX(${NAME_WIDTH / el.offsetWidth})` : "none";
}

function setImg(el, src) {
  const safe = safeSrc(src);
  if (safe) el.src = safe;
  else el.removeAttribute("src");
}

const num = (v) => (typeof v === "number" ? v : "-");

async function renderMvp(d) {
  $("mvp-name").textContent = String(d.name || "").toUpperCase();
  $("mvp-kda").textContent = `${num(d.kills)}/${num(d.deaths)}/${num(d.assists)}`;
  $("mvp-gpm").textContent = num(gpm(d.gold, d.clock));
  $("mvp-kpm").textContent = typeof d.kpm === "number" ? d.kpm.toFixed(1) : "-";
  $("mvp-items").replaceChildren(...[0, 1, 2, 3, 4, 5].map((i) => {
    const it = d.items?.[i];
    const item = document.createElement("div");
    item.className = "item";
    const src = safeSrc(it?.src);
    const icon = document.createElement(src ? "img" : "div");
    if (src) icon.src = src;
    else icon.className = "empty";
    item.append(icon, String(it?.name || ""));
    return item;
  }));
  setImg($("mvp-hero"), d.hero);
  setImg($("mvp-photo"), d.photo);
  $("mvp-photo").style.transform = photoTransform(d.photoView);
  await document.fonts.ready; // measure the name in Anton, not the fallback
  fitName($("mvp-name"));
}

function handle(data) {
  if (data?.type === "mvp-photo-view") {
    // not saved here: the full mvp message sent when the slider is let go carries and keeps it
    $("mvp-photo").style.transform = photoTransform(data.view);
    return;
  }
  if (data?.type !== "mvp" || !data.data || typeof data.data !== "object") return;
  fresh = true;
  const { photo = null, ...rest } = data.data;
  try {
    localStorage.setItem("mvp", JSON.stringify(rest));
  } catch { /* storage full: still shown, just not kept across a reload */ }
  if (photo !== keptPhoto) { // stats resend every few seconds: write the photo only when it changes
    keptPhoto = photo;
    setPhoto(SHOWN_KEY, safeSrc(photo)).catch(() => {});
  }
  renderMvp(data.data);
}

let fresh = false; // a message came in: the saved state is out of date
let keptPhoto;
(async () => {
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem("mvp") || "null");
  } catch { /* bad saved value: wait for the controller */ }
  if (!saved) return;
  const photo = await getPhoto(SHOWN_KEY).catch(() => null);
  if (!fresh) renderMvp({ ...saved, photo });
})();

const channel = new BroadcastChannel("team_channel");
channel.addEventListener("message", (e) => handle(e.data));
onMessage(handle);
channel.postMessage({ type: "mvp-request" });
onOpen(() => send({ type: "mvp-request" }));

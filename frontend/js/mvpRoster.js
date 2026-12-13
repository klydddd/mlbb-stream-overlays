// controller.html side of the MVP controller (mvp-controller.html, any device): answers its
// { type: "mvp-roster-request" } with the team names, player names and photos and the hero picks,
// over BroadcastChannel and WebSocket, and { type: "mvp-photo-request", key } with the full-size copy
// of that photo ({ type: "mvp-photo", key, data }) when this browser uploaded it (js/photoStore.js).
// Also points the toolbar's MVP link at this room.
import { send, onMessage } from "./websocketClient.js?v=2";
import { getPhoto } from "./photoStore.js?v=1";

const channel = new BroadcastChannel("team_channel");
const get = (key) => localStorage.getItem(key) || "";
const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

function roster() {
  return {
    type: "mvp-roster",
    teams: { blue: get("blue-team-name"), red: get("red-team-name") },
    players: Object.fromEntries(SLOTS.map((n) => [n, { name: get(`player-name-${n}`), photo: get(`player-photo-${n}`) }])),
    picks: Object.fromEntries(SLOTS.map((n) => [n, get(`heroPick-${n}`)])),
  };
}

// only the controller that has the copy answers (the other one, if any, stays quiet)
async function fullPhoto(key) {
  if (typeof key !== "string") return null;
  const data = await getPhoto(key).catch(() => null);
  return data ? { type: "mvp-photo", key, data } : null;
}

async function answer(data, reply) {
  if (data?.type === "mvp-roster-request") reply(roster());
  if (data?.type === "mvp-photo-request") {
    const msg = await fullPhoto(data.key);
    if (msg) reply(msg);
  }
}

channel.addEventListener("message", (e) => answer(e.data, (msg) => channel.postMessage(msg)));
onMessage((data) => answer(data, send));

const link = document.getElementById("mvp-link");
if (link) link.href = `mvp-controller.html${location.search}`; // websocketClient has put ?room= in the URL by now

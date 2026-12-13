// draftRead.js — fills the controller's pick and ban boxes from the stats reader's draft screen reads
// (backend/ingame_stats_bot.py run, draft_reader.py), as if the operator typed the hero and pressed
// Enter: js/control.js saves and sends it (with draftGuard's one-hero rule), so every display follows
// the usual way. Only the controller that runs OBS (THIS CONTROLLER RUNS OBS) applies it, so the tablet
// doesn't apply each read twice, and only into an empty box: the operator's own entry always wins.
import { onMessage } from "./websocketClient.js?v=2";
import { drivesObs } from "./obsWebsocket/obsClient.js?v=2";
import { heroes } from "./hero.js?v=5";
import { draftReadTarget } from "./draftReadCore.js?v=2";

onMessage((msg) => {
  if (msg?.type !== "draft-read" || !drivesObs()) return;
  const target = draftReadTarget(msg, heroes, (id) => document.getElementById(id)?.value);
  const input = target && document.getElementById(target.id);
  if (!input) return;
  input.value = target.name;
  input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
});

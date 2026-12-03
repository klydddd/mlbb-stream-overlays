// SHOW DISPLAY (DRAFT CONTROL): creates the "Draft Overlay" browser source in OBS's current
// scene, showing this site's display.html in this controller's room. If a source with that
// name already exists, it is pointed at that URL instead.
//
// Uses the shared OBS WebSocket v5 client (js/obsWebsocket/obsClient.js) with the address and
// password from OBS SETTINGS. No password lives in this file: the old version had one
// hardcoded (and used a handshake OBS v5 rejects), so change that OBS password if it is still
// in use.
import { connectSaved, errorText } from "./obsClient.js?v=2";

const SOURCE_NAME = "Draft Overlay";
const button = document.getElementById("show-display-button");
const status = document.getElementById("obs-status");

function setStatus(text, kind = "") {
  if (!status) return;
  status.textContent = text;
  status.dataset.kind = kind;
}

function displayUrl() {
  const url = new URL("display.html", location.href);
  const room = new URLSearchParams(location.search).get("room");
  url.search = room ? `?room=${encodeURIComponent(room)}` : "";
  return url.toString();
}

let busy = false;

async function showDisplay() {
  if (busy) return;
  busy = true;
  if (button) button.disabled = true;
  setStatus("CONNECTING TO OBS…");
  let obs;
  try {
    obs = await connectSaved();
    const url = displayUrl();
    const { inputs = [] } = await obs.request("GetInputList", { inputKind: "browser_source" });
    if (inputs.some((i) => i.inputName === SOURCE_NAME)) {
      await obs.request("SetInputSettings", { inputName: SOURCE_NAME, inputSettings: { url, width: 1920, height: 1080 } });
      setStatus(`"${SOURCE_NAME.toUpperCase()}" NOW SHOWS THIS ROOM`, "ok");
      return;
    }
    const { currentProgramSceneName: sceneName } = await obs.request("GetCurrentProgramScene");
    await obs.request("CreateInput", {
      sceneName,
      inputName: SOURCE_NAME,
      inputKind: "browser_source",
      inputSettings: { url, width: 1920, height: 1080 },
      sceneItemEnabled: true,
    });
    setStatus(`"${SOURCE_NAME.toUpperCase()}" ADDED TO ${String(sceneName).toUpperCase()}`, "ok");
  } catch (err) {
    setStatus(errorText(err), "error");
  } finally {
    obs?.close();
    busy = false;
    if (button) button.disabled = false;
  }
}

button?.addEventListener("click", showDisplay);

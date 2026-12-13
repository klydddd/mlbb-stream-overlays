// Post-match check page: draw the boxes calibrate-postgame asks for on a screenshot and see what the real
// reader (backend/postgame_check.py via the relay's /api/postgame routes) makes of them. Check only.
import { heroIcon, itemIcon } from "./iconManifest.js?v=1";
import { send, onMessage } from "./websocketClient.js?v=2";
import * as api from "./heroStatsApi.js?v=5";

const $ = (id) => document.getElementById(id);
const HALVES = ["left", "right"];
const PARTS = ["portrait", "item-1", "item-2", "item-3", "item-4", "item-5", "item-6"];
const TEXT_PARTS = ["name", "kda", "gold"]; // read as text (backend/icon_match.read_texts)
const ROW_PARTS = [...PARTS, ...TEXT_PARTS];
// drawn.table.duration here is the server's top-level "duration" box (toServer / fromServer)
const STEPS = [...HALVES.flatMap((h) => ["portrait", ...TEXT_PARTS, ...PARTS.slice(1), "last"].map((p) => [h, p])),
    ["table", "duration"]];
const MIN = 4; // image px: smaller is a click, not a box
const UNKNOWN = "?";

const img = $("pc-img"), canvas = $("pc-canvas"), boxesEl = $("pc-boxes"), stage = $("pc-stage");
let file = null, imageId = null, gen = 0, scale = 1;
const EMPTY = () => ({ left: {}, right: {}, table: {} });
let drawn = EMPTY(), history = [], result = null;
let busy = false, again = false, error = "";

const LABELS = { last: "row 5 portrait", portrait: "row 1 portrait", name: "row 1 player name (text only, not the gender icon)",
    kda: "row 1 K D A (all three numbers, evenly around them)", gold: "row 1 gold", duration: "the 'Duration 12:34' line" };
const label = (p) => LABELS[p] ?? `row 1 item ${p.slice(5)}`;
const nextStep = () => STEPS.find(([h, p]) => !drawn[h][p]);
const halfDone = (h) => [...ROW_PARTS, "last"].every((p) => drawn[h][p]);
const toServer = (d) => ({ left: d.left, right: d.right, duration: d.table.duration });
const fromServer = ({ duration, ...halves }) => ({ left: {}, right: {}, ...halves, table: duration ? { duration } : {} });
const text = (v) => (v ?? "?");
const pretty = (slug) => slug.replace(/-s-/g, "'s ").replace(/-/g, " ");

// rows 1-5 of one half, evenly spaced between row 1 and row 5 (player_stats.grid_rows; the server's regions are the
// ones read, these only draw the boxes before a read comes back)
function gridRows(h) {
    const first = drawn[h], last = first.last;
    const dx = last[0] - first.portrait[0], dy = last[1] - first.portrait[1];
    return [0, 1, 2, 3, 4].map((r) => Object.fromEntries(ROW_PARTS.map((p) => {
        const [x, y, w, hh] = first[p];
        return [p, [x + Math.round((r * dx) / 4), y + Math.round((r * dy) / 4), w, hh]];
    })));
}

function regions() {
    if (result && result.gen === gen && result.forDrawn === JSON.stringify(drawn)) return result.regions;
    const out = {};
    for (const h of HALVES) {
        if (!halfDone(h)) continue;
        gridRows(h).forEach((row, i) => ROW_PARTS.forEach((p) => (out[`${h}-${i + 1}-${p}`] = row[p])));
    }
    if (drawn.table.duration) out.duration = drawn.table.duration;
    return out;
}

function unsure(key) {
    if (!result) return false;
    if (key === "duration") return result.read.duration == null;
    const [h, r, ...rest] = key.split("-"), part = rest.join("-"), row = result.read[`${h}-${r}`];
    if (!row) return false;
    if (part === "kda") return ["k", "d", "a"].some((s) => row[s] == null);
    if (part === "name" || part === "gold") return row[part] == null;
    return part === "portrait" ? row.hero === null : row.items[Number(part.slice(5)) - 1] === UNKNOWN;
}

// ---------- drawing ----------
function place(el, [x, y, w, h]) {
    Object.assign(el.style, { left: `${x * scale}px`, top: `${y * scale}px`, width: `${w * scale}px`, height: `${h * scale}px` });
}

function renderBoxes() {
    boxesEl.replaceChildren();
    const reg = regions();
    for (const [key, box] of Object.entries(reg)) {
        const [h, r, ...rest] = key.split("-"), part = rest.join("-");
        if (key === "duration" || r === "1" || (r === "5" && part === "portrait")) continue; // the operator's own boxes, drawn below
        const el = document.createElement("div");
        el.className = `pc-box auto ${h}${unsure(key) ? " q" : ""}`;
        place(el, box);
        boxesEl.append(el);
    }
    for (const [h, p] of STEPS) {
        const box = drawn[h][p];
        if (!box) continue;
        const el = document.createElement("div");
        const key = h === "table" ? p : p === "last" ? `${h}-5-portrait` : `${h}-1-${p}`;
        el.className = `pc-box drawn ${h}${unsure(key) ? " q" : ""}`;
        el.dataset.h = h;
        el.dataset.p = p;
        el.title = `${h} ${label(p)}`;
        const handle = document.createElement("div");
        handle.className = "h";
        el.append(handle);
        place(el, box);
        boxesEl.append(el);
    }
}

function renderStep() {
    const el = $("pc-step"), step = nextStep();
    el.classList.toggle("done", !!file && !step);
    if (!file) el.textContent = "Open a post-match screenshot or pick a sample.";
    else if (step) {
        const i = STEPS.findIndex(([h, p]) => h === step[0] && p === step[1]);
        const where = step[0] === "table" ? "TABLE" : `${step[0].toUpperCase()} half`;
        el.textContent = `Draw: ${where}, ${label(step[1])} (${i + 1}/${STEPS.length}). Drag a box tightly around it.`;
    } else el.textContent = busy ? "Reading…" : `All ${STEPS.length} boxes drawn. Drag a box to move it, its corner to resize: every change re-reads.`;
    if (error) {
        const e = document.createElement("span");
        e.className = "err";
        e.textContent = `  ${error}`;
        el.append(e);
    }
    $("pc-undo").disabled = !history.length;
    $("pc-send-btn").disabled = !file || !!step || busy || !result;
    $("pc-clear").disabled = !STEPS.some(([h, p]) => drawn[h][p]);
}

function renderScore() {
    const el = $("pc-score");
    if (!result || nextStep()) {
        el.textContent = "No read yet";
        el.classList.remove("bad");
        return;
    }
    const { answered, slots } = result.score, pct = Math.round((100 * answered) / slots);
    el.replaceChildren("Recognised ", Object.assign(document.createElement("b"), { textContent: `${answered}/${slots}` }), ` ${pct}%`);
    el.classList.toggle("bad", pct < 90);
}

function cropCanvas(box) {
    const c = document.createElement("canvas");
    c.width = c.height = 88;
    const [x, y, w, h] = box;
    c.getContext("2d").drawImage(img, x, y, w, h, 0, 0, 88, 88);
    return c;
}

function cell(box, value, isHero) {
    const el = document.createElement("div"), pair = document.createElement("div"), name = document.createElement("div");
    pair.className = "pc-pair";
    name.className = "pc-name";
    pair.append(cropCanvas(box));
    const icon = value && value !== UNKNOWN ? (isHero ? heroIcon(value) : itemIcon(value)) : null;
    if (icon) {
        pair.append(Object.assign(document.createElement("img"), { src: icon, alt: value }));
        name.textContent = pretty(value);
    } else {
        const none = document.createElement("div");
        none.className = "none";
        const empty = !isHero && value === null;
        none.textContent = empty ? "EMPTY" : "?";
        pair.append(none);
        name.textContent = empty ? "" : "not sure";
        el.classList.add(empty ? "empty" : "q");
    }
    el.className += ` pc-cell${isHero ? " hero" : ""}`;
    el.append(pair, name);
    return el;
}

function renderPanel() {
    const panel = $("pc-panel");
    if (!result || nextStep()) return;
    panel.replaceChildren(Object.assign(document.createElement("div"), {
        className: `pc-text${result.read.duration == null ? " q" : ""}`,
        textContent: `DURATION ${result.read.duration == null ? "?" : `${Math.floor(result.read.duration / 60)}:${String(result.read.duration % 60).padStart(2, "0")}`}`,
    }));
    for (const h of HALVES) {
        panel.append(Object.assign(document.createElement("div"), { className: `pc-half ${h}`, textContent: `${h.toUpperCase()} HALF` }));
        for (let r = 1; r <= 5; r++) {
            const key = `${h}-${r}`, read = result.read[key], row = document.createElement("div");
            row.className = "pc-row";
            row.append(Object.assign(document.createElement("div"), { className: "pc-rn", textContent: String(r) }));
            row.append(cell(result.regions[`${key}-portrait`], read.hero, true));
            read.items.forEach((v, i) => row.append(cell(result.regions[`${key}-item-${i + 1}`], v, false)));
            const unread = ["name", "k", "d", "a", "gold"].some((f) => read[f] == null);
            panel.append(row, Object.assign(document.createElement("div"), {
                className: `pc-text${unread ? " q" : ""}`,
                textContent: `${text(read.name)}  ·  ${text(read.k)}/${text(read.d)}/${text(read.a)}  ·  ${text(read.gold)} gold`,
            }));
        }
    }
}

function render() {
    renderBoxes();
    renderStep();
    renderScore();
    renderPanel();
}

// ---------- the reader ----------
async function detail(res) {
    try {
        return (await res.json()).detail || res.statusText;
    } catch {
        return `${res.status} ${res.statusText}`;
    }
}

async function ensureImage(myGen) {
    if (imageId) return;
    const res = await fetch("/api/postgame/image", { method: "POST", body: file });
    if (!res.ok) throw new Error(await detail(res));
    const id = (await res.json()).id;
    if (myGen === gen) imageId = id;
}

async function readNow() {
    const myGen = gen, forDrawn = JSON.stringify(drawn);
    const post = () => fetch("/api/postgame/read", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: imageId, boxes: toServer(drawn) }),
    });
    await ensureImage(myGen);
    let res = await post();
    if (res.status === 409) { // the relay restarted or dropped the image: send it again
        imageId = null;
        await ensureImage(myGen);
        res = await post();
    }
    if (!res.ok) throw new Error(await detail(res));
    const data = await res.json();
    if (myGen === gen) result = { ...data, gen: myGen, forDrawn };
}

async function scheduleRead() {
    if (!file || nextStep()) return;
    if (busy) {
        again = true;
        return;
    }
    busy = true;
    again = false;
    error = "";
    renderStep();
    try {
        await readNow();
    } catch (e) {
        error = e instanceof TypeError ? "The relay isn't reachable: open this page from it (http://localhost:8080/postgame-check.html)." : String(e.message || e);
    } finally {
        busy = false;
    }
    render();
    if (again) scheduleRead();
}

// ---------- pointer: draw, move, resize ----------
let drag = null;

function toImage(e) {
    const rect = boxesEl.getBoundingClientRect();
    return [(e.clientX - rect.left) / scale, (e.clientY - rect.top) / scale];
}

boxesEl.addEventListener("pointerdown", (e) => {
    if (!file || e.button !== 0) return;
    error = "";
    const [px, py] = toImage(e), boxEl = e.target.closest(".pc-box.drawn");
    if (boxEl) {
        const { h, p } = boxEl.dataset;
        drag = { mode: e.target.classList.contains("h") ? "resize" : "move", h, p, px, py, orig: [...drawn[h][p]], before: JSON.stringify(drawn) };
    } else {
        const step = nextStep();
        if (!step) return;
        const live = document.createElement("div");
        live.className = `pc-box live ${step[0]}`;
        boxesEl.append(live);
        drag = { mode: "draw", h: step[0], p: step[1], px, py, live };
    }
    boxesEl.setPointerCapture(e.pointerId);
    e.preventDefault();
});

boxesEl.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const [x, y] = toImage(e), dx = x - drag.px, dy = y - drag.py;
    if (drag.mode === "draw") {
        drag.rect = [Math.min(x, drag.px), Math.min(y, drag.py), Math.abs(dx), Math.abs(dy)].map(Math.round);
        place(drag.live, drag.rect);
        return;
    }
    const [ox, oy, ow, oh] = drag.orig;
    drawn[drag.h][drag.p] = drag.mode === "move"
        ? [Math.round(ox + dx), Math.round(oy + dy), ow, oh]
        : [ox, oy, Math.max(MIN, Math.round(ow + dx)), Math.max(MIN, Math.round(oh + dy))];
    renderBoxes();
});

function endDrag() {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (d.mode === "draw") {
        d.live.remove();
        if (d.rect && d.rect[2] >= MIN && d.rect[3] >= MIN) {
            history.push(JSON.stringify(drawn));
            drawn[d.h][d.p] = d.rect;
        }
    } else if (JSON.stringify(drawn) !== d.before) history.push(d.before);
    render();
    scheduleRead();
}
boxesEl.addEventListener("pointerup", endDrag);
boxesEl.addEventListener("pointercancel", endDrag);

// ---------- images, zoom, buttons ----------
function applyZoom() {
    if (!img.naturalWidth) return;
    const z = $("pc-zoom").value;
    scale = z === "fit" ? (stage.clientWidth - 4) / img.naturalWidth : Number(z);
    canvas.style.width = `${img.naturalWidth * scale}px`;
    canvas.style.height = `${img.naturalHeight * scale}px`;
    renderBoxes();
}

function loadImage(blob, sampleName) {
    gen += 1;
    file = blob;
    imageId = null;
    result = null;
    error = "";
    drawn = EMPTY();
    history = [];
    $("pc-claude").disabled = !sampleName;
    $("pc-panel").replaceChildren(Object.assign(document.createElement("p"), {
        className: "pc-hint", textContent: `Draw all ${STEPS.length} boxes (11 per half + the duration) and every row's read shows here.`,
    }));
    if (img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
    img.onload = () => {
        canvas.hidden = false;
        $("pc-drop").hidden = true;
        applyZoom();
        render();
    };
    img.src = URL.createObjectURL(blob);
}

function openFile(f) {
    if (!f || !/^image\/(png|jpeg)$/.test(f.type)) {
        error = "Only PNG or JPEG screenshots.";
        renderStep();
        return;
    }
    $("pc-sample").value = "";
    loadImage(f, "");
}

$("pc-file").addEventListener("change", (e) => openFile(e.target.files[0]));
stage.addEventListener("dragover", (e) => {
    e.preventDefault();
    stage.classList.add("over");
});
stage.addEventListener("dragleave", () => stage.classList.remove("over"));
stage.addEventListener("drop", (e) => {
    e.preventDefault();
    stage.classList.remove("over");
    openFile(e.dataTransfer.files[0]);
});

$("pc-sample").addEventListener("change", async (e) => {
    const name = e.target.value;
    if (!name) return;
    try {
        const res = await fetch(`/api/postgame/samples/${encodeURIComponent(name)}`);
        if (!res.ok) throw new Error(await detail(res));
        loadImage(await res.blob(), name);
    } catch (err) {
        error = String(err.message || err);
        renderStep();
    }
});

$("pc-claude").addEventListener("click", async () => {
    const name = $("pc-sample").value;
    if (!name) return;
    const res = await fetch(`/api/postgame/samples/${encodeURIComponent(name)}/boxes`);
    if (!res.ok) {
        error = await detail(res);
        renderStep();
        return;
    }
    history.push(JSON.stringify(drawn));
    drawn = fromServer(await res.json());
    render();
    scheduleRead();
});

function undo() {
    if (!history.length) return;
    drawn = JSON.parse(history.pop());
    render();
    scheduleRead();
}
$("pc-undo").addEventListener("click", undo);
document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        undo();
    }
});

$("pc-clear").addEventListener("click", () => {
    history.push(JSON.stringify(drawn));
    drawn = EMPTY();
    render();
});

$("pc-zoom").addEventListener("change", applyZoom);
new ResizeObserver(() => $("pc-zoom").value === "fit" && applyZoom()).observe(stage);

// ---------- preview on the summary page (postgame.html, same room): nothing is saved ----------
const room = new URLSearchParams(location.search).get("room"); // websocketClient made one if missing
const channel = new BroadcastChannel("team_channel");
$("pc-room").replaceChildren("Room ", Object.assign(document.createElement("b"), { textContent: room || "?" }));

let lastPreview = null; // resent to summary pages that load later (memory only)

function sendPreview(players, gameId, duration) {
    lastPreview = { type: "postgame-preview", players, gameId: gameId || null, duration: duration ?? null, at: Date.now() };
    channel.postMessage(lastPreview);
    return send(lastPreview);
}

channel.addEventListener("message", (e) => {
    if (e.data?.type === "postgame-preview-request" && lastPreview) channel.postMessage(lastPreview);
});
onMessage((data) => {
    if (data?.type === "postgame-preview-request" && lastPreview) send(lastPreview);
});

function sent(text, ok) {
    $("pc-sent").textContent = text;
    $("pc-sent").classList.toggle("ok", ok);
}

// the read in the table's order: left half -> blue rows (right -> blue with Swap sides)
function tableOrder(read) {
    const [blue, red] = $("pc-swap").checked ? ["right", "left"] : ["left", "right"];
    const out = {};
    for (let r = 1; r <= 5; r++) {
        for (const [side, half] of [["blue", blue], ["red", red]]) {
            const v = read[`${half}-${r}`];
            out[`${side}-${r}`] = { hero: v.hero, itemNames: v.items, name: v.name, k: v.k, d: v.d, a: v.a, gold: v.gold };
        }
    }
    return out;
}

$("pc-send-btn").addEventListener("click", async () => {
    if (!result || nextStep()) return;
    const read = result.read;
    let players = {}, game = null, why = "no recorded game";
    try {
        const id = await api.getActiveTournamentId();
        game = id ? await api.latestTimeline(id) : null;
        const portraits = Object.fromEntries(Object.entries(game?.final?.players || {}).map(([k, p]) => [k, p?.portrait]));
        if (Object.keys(portraits).length) {
            const res = await fetch("/api/postgame/pair", {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ read, portraits }),
            });
            if (!res.ok) throw new Error(await detail(res));
            players = (await res.json()).players || {};
            why = "nothing paired with the latest game";
        }
    } catch (e) {
        why = "the recorded game couldn't be loaded";
        console.warn("[postgame-check] pairing", e);
    }
    const paired = Object.keys(players).length;
    if (!paired) players = tableOrder(read);
    const relay = sendPreview(players, paired ? game?.id : null, read.duration);
    sent(paired ? `Sent: ${paired} rows paired with the latest recorded game.`
        : `Sent in table order (${why}).`, true);
    if (!relay) sent(`${$("pc-sent").textContent} Relay not connected: only summary tabs in this browser got it.`, false);
});

$("pc-unsend").addEventListener("click", () => {
    sendPreview(null);
    sent("Preview cleared: the summary shows the saved game again.", true);
});

(async () => {
    try {
        const res = await fetch("/api/postgame/samples");
        if (!res.ok) throw new Error(await detail(res));
        for (const name of (await res.json()).samples) {
            $("pc-sample").append(Object.assign(document.createElement("option"), { value: name, textContent: name }));
        }
    } catch {
        $("pc-sample").disabled = true;
        error = "The relay isn't reachable: open this page from it (http://localhost:8080/postgame-check.html).";
        renderStep();
    }
})();

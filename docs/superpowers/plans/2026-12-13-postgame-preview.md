# Check Page -> Summary Preview Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** "Send to summary" on the check page previews the test read on `postgame.html#summary`, saving nothing.

**Architecture:** The relay pairs the read with the shown game's rows (`assign_rows`, the bot's code); the check page
sends `{type: "postgame-preview"}` over BroadcastChannel + WebSocket; `postgame.html` merges it over the shown row in
memory with a pure function from a new module.

**Tech Stack:** Python/OpenCV (existing), FastAPI relay, vanilla JS modules, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-13-postgame-preview-design.md`

## Global Constraints
- Nothing written: no Supabase write, no localStorage key, no stateMirror case, no file.
- The merge lives in a NEW module `js/postgamePreview.js` so `playerStatsCore.js` (imported by many pages) keeps its `?v=`.
- Bump `?v=` of every changed module at every import site (`postgameDisplay.js` v7 -> v8 in `postgame.html`,
  `postgameCheck.js` v1 -> v2 in `postgame-check.html`).
- Slugs only become URLs through `js/iconManifest.js` (unchanged path: `postgameRender.js`).
- Pair route: read must be the 10-row shape; portraits that aren't data URLs are skipped; body via the existing JSON route style.

## Review Focus
- Preview message from another room member with junk (non-string hero, 3 items, unknown key): ignored per field, no crash.
- Preview arriving before the summary has a row (Supabase slow): kept and applied when the row loads? No: dropped
  with the next load by design; it applies to whatever row is shown when it arrives (null row -> nothing to draw).
- Same preview over BC and WS: applied once (dedupe by `at`).
- `tournament-stats-changed` after a preview: the real data comes back (preview dropped).
- Check page opened without `?room=`: websocketClient makes a room; the toolbar shows it so the operator sees the mismatch.

---

### Task 1: pair route
**Files:** Modify `backend/postgame_check.py`, `backend/server/server.py`; Test `backend/tests/test_postgame_check.py`
**Interfaces:** Produces `pair(read, portraits) -> {"blue-3": {"hero", "itemNames"}}` (ValueError on a bad read shape);
route `POST /api/postgame/pair {read, portraits}` -> `{"players": ...}`, 400 on ValueError.
- [ ] Tests: `test_pair_with_crops_of_the_same_screenshot` (6.png: read it, cut each portrait crop from the frame,
  encode as PNG data URLs keyed blue-r <- left-r and red-r <- right-r, pair -> 10 rows, blue-r hero == read left-r hero);
  `test_pair_skips_bad_portraits` (all "nope" -> {}); `test_pair_rejects_bad_read` ({"left-1": 3} -> ValueError).
- [ ] Run -> fail; implement (matchers from `_get_matchers`, `icon_match.assign_rows`, `crop_from_data_url`); run -> OK; full suite OK.
- [ ] Route + curl check on a test relay; commit.

### Task 2: summary page applies previews
**Files:** Create `frontend/js/postgamePreview.js`, `frontend/tests/postgamePreview.test.mjs`; Modify `frontend/js/postgameDisplay.js`, `frontend/postgame.html`
**Interfaces:** `withPreview(row, players) -> row` (new object; `final.players[key].hero` / `.itemNames` replaced for
valid keys `blue-1..red-5`; hero string|null, itemNames 6 x (string|null); invalid fields ignored; row without final -> row).
- [ ] Node tests: replaces hero/items for given keys only; leaves the input row untouched; junk ignored
  (hero 5, itemNames of length 3, key "green-1"); null row -> null; players null -> same row.
- [ ] Implement; `postgameDisplay.js`: `preview` + `lastPreviewAt` in memory, `postgame-preview` message sets/clears it
  and re-renders the data; `load()` drops it; `renderData` uses `withPreview(row, preview)`. Bump v8. Commit.

### Task 3: check page sends it
**Files:** Modify `frontend/postgame-check.html`, `frontend/js/postgameCheck.js`, `frontend/css/postgameCheck.css`
- [ ] Toolbar: room label, "Send to summary" (enabled with a full read), "Swap sides" checkbox, "Clear preview".
  Send: `latestTimeline(active tournament)` -> portraits `final.players[key].portrait`; POST pair; empty / no game /
  error -> table order (left -> blue unless swapped); message `{type: "postgame-preview", players, gameId, at}` via
  BroadcastChannel `team_channel` + `send`. Status line says "Sent: N rows paired with the latest game" or
  "Sent in table order (no recorded game / nothing paired)".
- [ ] By hand in Chrome: check page + `postgame.html?room=X&mock=1#summary` in the same room; send -> summary icons
  change; clear -> back; console clean. Commit.

### Task 4: launchers + docs
- [ ] `.command` / `.bat` test option: ask for the controller address (existing `ask_url`), open the check page with
  its room. CLAUDE.md sentence. Commit (with the earlier uncommitted launcher option).

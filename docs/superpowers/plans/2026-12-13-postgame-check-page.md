# Post-match Check Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local page where the operator draws the post-match boxes on a screenshot and sees the real reader's answers.

**Architecture:** `backend/postgame_check.py` holds the logic (samples, box expansion, image store, read) as plain
functions; `server/server.py` adds thin routes over it; `frontend/postgame-check.html` draws boxes and shows results.

**Tech Stack:** Python 3 + OpenCV + numpy (existing), FastAPI (existing relay), vanilla HTML/CSS/JS.

**Spec:** `docs/superpowers/specs/2026-12-13-postgame-check-page-design.md`

## Global Constraints
- No new dependencies (no httpx: routes are verified with curl, logic with unittest).
- Nothing writes `ingame_stats_config.json` or any file. Check only.
- Nothing the client sends becomes a path: samples are looked up by name in `postgame_samples/config.json`'s keys.
- Image upload: PNG/JPEG decoded by `cv2.imdecode`, max 25 MB; bad input -> 400.
- cv2 / icon matchers load on first use, so `server.py` still imports without OpenCV.
- The read route is a sync `def` (FastAPI runs it in a thread): the WebSocket relay keeps flowing during a read.
- Vanilla JS module, no build step; Anton + light blue / orange; module `?v=1`.

## Review Focus
- An image id the server forgot (restart, evicted): read returns 409 and the page uploads again, no stuck state.
- Boxes partly outside the image (dragged off the edge): read still answers (crop clips / around() pads), never 500.
- A box with zero or negative size from a click without drag: rejected by the page (min 4 px), 400 from the server.
- Sample names with `..` or slashes: 404, never a file read.
- Huge screenshots (2746x1908): the page stays responsive; boxes are in image pixels, not screen pixels.

---

### Task 1: `backend/postgame_check.py`

**Files:**
- Create: `backend/postgame_check.py`
- Test: `backend/tests/test_postgame_check.py`

**Interfaces:**
- Produces:
  - `PARTS = ["portrait", "item-1", ..., "item-6"]`
  - `samples() -> list[str]`: names in `postgame_samples/config.json` whose file exists, sorted by number.
  - `sample_path(name) -> str | None`: absolute path only when `name in samples()`.
  - `drawn_boxes(regions) -> {"left"|"right": {"portrait", "item-1".."item-6", "last": [x,y,w,h]}}` (row 1 parts + row 5 portrait).
  - `expand(drawn) -> {"left-1-portrait": [x,y,w,h], ...}` 70 boxes via `player_stats.grid_rows(first, last, "portrait")`;
    raises `ValueError` on a missing part or a box that isn't 4 ints with w, h >= 4.
  - `store(data: bytes) -> (id: str, width, height)`; raises `ValueError` (too big / not an image). Keeps the newest 4.
  - `read(image_id, drawn) -> {"regions": ..., "read": read_frame output, "score": {"answered", "slots"}}`;
    raises `KeyError` for an unknown id. Matchers built once, lazily (same settings as `ingame_stats_bot.postgame_reader`).

- [ ] **Step 1: Write the failing tests** — `test_samples_list_known_names` (contains "1.png", no non-config names);
  `test_sample_path_refuses_unknown` (`"../server/server.py"`, `"nope.png"` -> None); `test_drawn_boxes_round_trip`
  (`expand(drawn_boxes(cfg["6.png"])) == cfg["6.png"]`); `test_expand_rejects_bad_box` (w=0, missing "item-3", 3 numbers -> ValueError);
  `test_store_rejects_non_image` (b"hello" -> ValueError); `test_read_sample_6` (store 6.png bytes, read with its drawn boxes:
  right-1 item 5 == "valkyrie-s-shield", left-4 hero == "lunox", score answered == 70);
  `test_read_unknown_id` (KeyError); `test_read_box_off_the_edge` (shift every box 30 px past the right edge of 6.png's
  width for the right half: returns 70 regions without raising).
- [ ] **Step 2: Run** `cd backend && .stats-venv-mac/bin/python -m unittest tests.test_postgame_check` — Expected: ImportError.
- [ ] **Step 3: Implement** the module. `read` uses `icon_match.read_frame`; score = slots whose answer is a slug or empty
  (hero non-None; item not "?"), out of 70.
- [ ] **Step 4: Run** the same command — Expected: OK. Then the whole suite: `python -m unittest discover -s tests -t .` — Expected: OK.
- [ ] **Step 5: Commit** `git add backend/postgame_check.py backend/tests/test_postgame_check.py && git commit -m "Post-match check: samples, box expansion and reads for the check page"`

### Task 2: relay routes (`backend/server/server.py`)

**Interfaces:**
- Consumes: Task 1's functions (imported inside each route, with `sys.path` including `backend/`).
- Produces:
  - `GET /api/postgame/samples` -> `{"samples": [...]}`
  - `GET /api/postgame/samples/{name}` -> the image file (`FileResponse`), 404 when `sample_path` is None
  - `GET /api/postgame/samples/{name}/boxes` -> `drawn_boxes(...)`, 404 likewise
  - `POST /api/postgame/image` (raw body bytes) -> `{"id", "width", "height"}`; 400 on ValueError
  - `POST /api/postgame/read` `{"id", "boxes"}` -> Task 1 `read` result; 409 on KeyError, 400 on ValueError
  - All above the static mount; `read` and `image` are sync `def`.

- [ ] **Step 1: Add the routes.**
- [ ] **Step 2: Verify with curl** against `uvicorn server:app --port 8099` run from `backend/server` with the stats venv:
  samples list 200; `/api/postgame/samples/..%2Fserver.py` 404; upload `postgame_samples/6.png` -> id; read with
  `boxes` from `/boxes` -> JSON whose `read["left-4"]["hero"] == "lunox"`; read with a made-up id -> 409; upload `b"x"` -> 400.
  `/api/health` and `/` still 200. Stop the server.
- [ ] **Step 3: Commit** `git commit -m "Relay: post-match check routes"`

### Task 3: the page

**Files:**
- Create: `frontend/postgame-check.html`, `frontend/js/postgameCheck.js`, `frontend/css/postgameCheck.css`
- Modify: `frontend/index.html` (one link)

**Interfaces:** consumes Task 2's routes; icons from `Assets/icons/{heroes,items}/<slug>.png` for slugs in
`js/iconManifest.js` (`heroIcon` / `itemIcon`).

- [ ] **Step 1: Build the page.** Toolbar: Open screenshot (file input + drop), sample select, "Show Claude's boxes",
  Clear boxes, zoom (fit / 100-400%), score. Stage: the image with absolutely positioned boxes in image pixels times
  the view scale. Drawing steps per half: row 1 portrait, items 1-6, row 5 portrait (the step's name shown above the
  stage; Undo removes the last box). Once a half's 8 boxes exist its rows 2-4 come from the server's `regions`.
  Drawn boxes move by dragging and resize by a corner handle; release -> read (one request in flight, latest wins).
  Side panel: 10 rows, each the portrait crop + matched hero icon, then 6 items (crop beside icon; "?" red; empty marked),
  crops cut client-side from the loaded image with a canvas.
- [ ] **Step 2: Check by hand** in Chrome at `http://localhost:8080/postgame-check.html` with the relay running:
  pick 6.png, Show Claude's boxes -> 100% score and Lunox; draw boxes by hand on 17.jpeg; drag one item box off
  centre and see rows follow and the read update; open a screenshot from disk; console has no errors.
- [ ] **Step 3: Commit** `git commit -m "Post-match check page: draw the boxes, see the real reader's answers"`

### Task 4: docs
- [ ] **Step 1:** CLAUDE.md: one sentence under the post-match reader on `postgame-check.html` + `postgame_check.py`
  (check only, routes on the relay). Commit `git commit -m "CLAUDE.md: post-match check page"`.

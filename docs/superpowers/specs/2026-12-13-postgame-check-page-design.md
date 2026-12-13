# Post-match check page — design

## Why
The operator wants to see with their own hands that the post-match reader works with boxes a person draws,
imperfect ones included, instead of trusting Claude's tests. Check only: the page never changes the bot's setup.

## Approaches
- **A. Local page + relay endpoint running the real `read_frame` (chosen).** Exactly the bot's matcher, ~0.5 s a read,
  never out of date. Needs the relay running; not a claude.ai link.
- B. claude.ai artifact running a copy of `icon_match.py` in Pyodide. Shareable, but a 30-40 MB first load, slow reads
  and a copy to republish on every matcher change. Rejected: the point is trusting the real code.
- C. JavaScript port of the matcher. Rejected: a second matcher proves nothing about the first.

## What the operator does
1. Opens `http://localhost:8080/postgame-check.html` (linked from `index.html`).
2. Opens a screenshot from disk, or picks one of `backend/postgame_samples/`.
3. Draws, per half, the same boxes `calibrate-postgame` asks for: row 1 portrait, row 1 items 1-6, row 5 portrait.
   Rows 2-4 appear at once (same `grid_rows` math as the bot). Drawn boxes can be dragged and resized afterwards;
   rows 2-4 always follow, as they do for the bot (it only stores row 1 and row 5).
4. Every change re-reads. A side panel lists each row: the crop beside the matched wiki icon, "?" in red, empty slots
   marked. A total recognition score sits on top (slots answered with an icon or "empty", as on the results page).
5. For a sample, "Show Claude's boxes" loads the boxes from `postgame_samples/config.json` to compare.

## Backend (`server/server.py`)
- `GET /api/postgame/samples`: sample names that have boxes in `config.json`.
- `GET /api/postgame/samples/{name}`: that image, only for names in that list (no path from the client reaches the disk).
- `GET /api/postgame/samples/{name}/boxes`: Claude's 16 drawn boxes for it (row 1 + row 5 per half).
- `POST /api/postgame/read` `{image: data URL, boxes: {16 drawn boxes}}` -> `{regions: {all 70 boxes}, read: read_frame
  output}`. The image is decoded with `cv2.imdecode` (PNG/JPEG only, 25 MB cap); bad input -> 400.
  The heavy imports (cv2, icon matchers) load on first use, so the relay still starts without OpenCV.
- The page uploads the image once and sends it again only when it changes: the server keeps the last decoded image
  per short id (a handful at most, in memory), and reads name the id. Calls with an unknown id -> 409, the page re-uploads.

## Constraints
- No new dependencies. Vanilla HTML/CSS/JS like the rest of `frontend/`; Anton, the overlays' light blue / orange look.
- Nothing writes `ingame_stats_config.json` or any file.
- The relay listens on the LAN: input is validated, nothing from the client becomes a path.

## Non-goals
Saving boxes as the bot's calibration; grabbing frames from the live capture; editing rows 2-4 on their own.

## Tests
Backend unittest for the endpoints (samples list, unknown sample 404, read on a sample with its config boxes gives the
known answers, bad image 400). The page itself is checked by hand in the browser.

# Check page -> summary preview — design

## Why
While testing post-match boxes, the operator wants to see the test read on the real summary page
(`postgame.html#summary`), the way viewers would, without saving anything.

## Approaches
- **A. Preview, nothing saved (chosen).** The check page sends its read to the room; open summary pages redraw
  portraits and items with it. A reload or the next real game restores the saved data.
- B. Attach to the latest recorded game in Supabase like the bot. Rejected for testing: it overwrites the bot's read
  for that game, and a sloppy test box would go on air and into `review.html`.

## Behaviour
- The check page gets a room (`?room=` in its address; the launcher option asks for the controller address, like
  "Start reading stats", and opens the page in that room). The room shows in the toolbar.
- "Send to summary" (enabled once a read exists):
  1. Fetch the game the summary shows: newest final row of the active tournament (`latestTimeline` in
     `js/heroStatsApi.js`).
  2. Pair rows exactly like the bot: `POST /api/postgame/pair {read, portraits}` on the relay runs `assign_rows`
     (post-match portraits vs the recorded game's in-game portraits) -> `{"blue-3": {hero, itemNames}}`.
  3. No recorded game, Supabase unreachable, or nothing paired: table order (left -> blue, right -> red) with a
     "swap sides" switch, and the status line says so.
  4. Send `{type: "postgame-preview", players, gameId, at}` over BroadcastChannel + WebSocket. Status line: how many
     rows were paired and with which game.
- "Clear preview" sends `{type: "postgame-preview", players: null}`.
- `postgame.html`: keeps the preview in memory (never in localStorage, no stateMirror case) and redraws the summary
  with each previewed row's `hero` and `itemNames` over the shown game's. Unpaired rows keep the saved data.
  The preview is dropped on clear, on reload, and when the page loads another row (`tournament-stats-changed`).
  Works with `?mock=1` too (rows then come in table order: the mock game's portraits are from another match).
- Deduped by `at` (the message arrives over BC and WS).

## Constraints
- Nothing written: no Supabase write, no localStorage key, no file. The pair route only computes.
- Slugs still only become URLs through `js/iconManifest.js`.
- Pair route validates input: `read` is the 10-row shape, portraits are data URLs (bad ones skipped), size-capped.
- Module `?v=` bumped wherever a changed module is imported.

## Non-goals
Saving the preview; previewing the gold timeline; previewing names / K/D/A / gold (not read from the table).

## Tests
Backend: pair on a sample with crops cut from the same screenshot (pairs every row it recognised), bad portraits
skipped, bad read -> 400. Frontend: the merge (preview over a summary model) as a pure function in
`js/playerStatsCore.js` with node tests. By hand in Chrome: check page + summary tab in one room.

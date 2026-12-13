# Auto Draft: Picks by Banner Name — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Picks come from the banner's hero-name text in phase order, replacing card art matching.
**Architecture:** `DraftTracker` becomes a phase machine over the 17 draft phases; `DraftReader` OCRs only
the current pick phase's name boxes; the bot's calibration asks for one centre name box.
**Tech Stack:** Python 3.10, OpenCV, rapidocr-onnxruntime (installed), unittest.
**Spec:** `docs/superpowers/specs/2026-12-13-auto-draft-design.md` (section "Revision ... picks by banner name")

## Global Constraints
- Message unchanged: `{"type": "draft-read", "slot", "hero": <icon slug>}`; frontend untouched.
- Thresholds: OCR score >= 0.8, name ratio >= 0.85, STEADY_READS = 3. Banner shift 0.151 W, widen 1.12.
- Keep: ban icon reading (gated on a readable countdown), tick-down countdown confirmation, forget rules.

## Review Focus
1. A stale banner of an already-picked hero must not be sent to another slot (Task 1 test).
2. A missed read must not stall the order: a confirmed jump with no progress skips the phase (Task 1 test).
3. An early finish (all slots final) followed by the jump must not skip the next phase (Task 1 test).
4. A partial read ("Hira", "Lu") must not match a hero (Task 2 test).
5. Double phase: left -> first slot, right -> second (Task 2 sample test on 6.png / 7.png).

### Task 1: Phase machine (pure)
Files: `backend/draft_reader.py`, `backend/tests/test_draft_reader.py`
Produces: `PHASES` (17 lists of controller ids, FIVE_BAN order); `DraftTracker()` with
`pick_regions() -> {slot: "name-center"|"name-left"|"name-right"}` (empty outside pick phases),
`feed(bans: dict|None, names: dict[slot, slug|None], countdown: int|None, now) -> [(slot, slug)]`, `phase: int`.
Remove `read_picks` callback, `_lock_picks`, `base`.
- [ ] Tests: phase order + regions (phase 0 -> {}, after 6 bans -> {"pick-1": "name-center"}, then
  {"pick-2": "name-left", "pick-3": "name-right"}); name final after 3 steady reads; stale name (already
  final hero) never final; skip on confirmed jump without progress; no skip after an early finish;
  forget resets phase; bans/countdown tests kept.
- [ ] Run (fail), implement, run (pass), commit.

### Task 2: Name reading on samples
Files: `backend/draft_reader.py`, tests, `backend/draft_samples/` (add 5.png 6.png 7.png; config: drop pick
card boxes, add `name-center` [700, 525, 520, 70]; truth: drop `picks`, add `names` per region).
Produces: `hero_from_text(text, score, slugs) -> slug|None`; `banner_boxes(center, frame_w) -> {"name-left": box, "name-right": box}`;
`DraftReader(boxes, heroes, slugs, ocr, read_countdown)`; boxes(frame) now holds bans, countdown, name-center.
Remove `ArtMatcher`, `load_art`, `art_slug`, `read_picks`, `ART_*`, pick-card truth.
- [ ] Tests: `hero_from_text` ("BelerickX"->belerick, " Lunox"->lunox, "Yi Sun-shin"->yi-sun-shin, "Hira"/"Lu"/"" -> None, score 0.7 -> None);
  sample names: 5.png center hirara, 6.png right lunox, 7.png left belerick; wrong boxes on those frames read no hero different from truth;
  reader fed 6 ban finals then 5.png x3 sends pick-1 hirara.
- [ ] Run (fail), implement, run (pass), commit.

### Task 3: Bot, calibration, config, docs
Files: `backend/ingame_stats_bot.py` (cmd_calibrate_draft: bans, centre name box, countdown; draft_reader_for:
NameOCR + slugs from icons folder), `backend/ingame_stats_config.json` (live boxes: bans + countdown + name-center
from samples), launchers' text, CLAUDE.md.
- [ ] Dry run on 5.png with sample boxes after feeding bans; full suites green; commit.

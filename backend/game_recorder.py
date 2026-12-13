"""
Game recorder for ingame_stats_bot.py: turns the reader's live values into one record per
game (gold/KDA samples stamped with the in-game clock, tower/lord events, a final snapshot),
kept as local JSON + CSV in game_logs/ and pushed to an uploader (supabase_client.Uploader).

No capture code here: `update()` gets each frame's values, so it is tested with a fake clock.
"""

import contextlib
import csv
import glob
import json
import os
import time
import uuid
from datetime import datetime, timezone

SAMPLE_EVERY = 5      # game seconds between samples
END_AFTER = 10        # wall seconds with no readable clock = the game is over (victory screen)
MIN_GAME = 60         # game seconds; a shorter "game" (a misread, a remake) is dropped
UPLOAD_EVERY = 60     # wall seconds between local rewrites / uploads while a game runs
RESUME_WINDOW = 120   # wall seconds: a live file this fresh is the same game after a bot restart
NEW_GAME_CLOCK = 30   # a clock at or under this, well below the last one, is a new game

ROW_KEYS = [f"{side}-{r}" for side in ("blue", "red") for r in range(1, 6)]
PLAYER_STATS = ("gold", "k", "d", "a")
CSV_HEADER = (["clock", "blue_gold", "red_gold", "blue_kills", "red_kills",
               "blue_towers", "red_towers", "blue_lords", "red_lords"]
              + [f"{key}_{s}" for key in ROW_KEYS for s in PLAYER_STATS])


POST_FIELDS = ("hero", "itemNames", "name", "k", "d", "a", "gold")


def _merge_post(game, by_row, duration=None):
    """The post-match table's values over the game's final snapshot (the HUD's stay where the table
    gave none). A side with all 5 golds (kills) read gets their sum as its team gold (kills)."""
    final = game["final"]
    for key, post in by_row.items():
        player = final.setdefault("players", {}).setdefault(key, {})
        player.update({k: v for k, v in post.items() if k in POST_FIELDS and v is not None})
    for side in ("blue", "red"):
        rows = [by_row.get(f"{side}-{r}") or {} for r in range(1, 6)]
        for stat, team_key in (("gold", "gold"), ("k", "kills")):
            if all(isinstance(p.get(stat), int) for p in rows):
                final.setdefault("teams", {}).setdefault(side, {})[team_key] = sum(p[stat] for p in rows)
    if isinstance(duration, int) and duration > 0:
        game["duration_s"] = duration


def _iso(dt):
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_atomic(path, write):
    """Write to a temp file and swap it in, so a crash mid-write never leaves half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        write(f)
    os.replace(tmp, path)


class GameRecorder:
    def __init__(self, log_dir, uploader=None, tournament_fn=lambda: None):
        self.log_dir = log_dir
        self.uploader = uploader
        self.tournament_fn = tournament_fn
        os.makedirs(log_dir, exist_ok=True)
        self.game = None
        self.path = None
        self.last_final_path = None  # the last game this run finished, for attach_postgame
        self._reset_state()

    def _reset_state(self):
        self.last_clock = None
        self.none_since = None
        self.last_team = None
        self.last_values = {}
        self.last_crops = {}
        self.last_write = 0.0
        self.pending_post = None  # post-match (by_row, duration) read before this game ended

    # ---------- lifecycle ----------

    def update(self, clock, team, values, crops, now):
        """One frame. `clock` is None when this frame's clock couldn't be read.
        Returns "started", "ended" or None."""
        if clock is None:
            if self.game is None:
                return None
            if self.none_since is None:
                self.none_since = now
            if now - self.none_since >= END_AFTER:
                return self._end()
            return None
        self.none_since = None

        result = None
        if self.game is not None and clock <= NEW_GAME_CLOCK and clock < self.last_clock - NEW_GAME_CLOCK:
            self._end()
        if self.game is None:
            self._start(clock, now)
            result = "started"

        if values:
            self.last_values = values
        if crops:
            self.last_crops = crops
        self._events(clock, team)
        samples = self.game["samples"]
        if not samples or clock >= samples[-1][0] + SAMPLE_EVERY:
            samples.append(self._sample(clock, team, values))
        self.last_clock = clock

        if now - self.last_write >= UPLOAD_EVERY:
            self._save(now)
        return result

    def _start(self, clock, now):
        self._reset_state()
        self.last_write = now
        resumed = self._find_resumable(clock)
        if resumed:
            self.path, self.game = resumed
            self.last_clock = self.game["samples"][-1][0] if self.game["samples"] else clock
            return
        started = datetime.now(timezone.utc)
        gid = str(uuid.uuid4())
        self.game = {
            "id": gid,
            "tournament_id": self.tournament_fn(),
            "status": "live",
            "partial": clock > NEW_GAME_CLOCK,
            "started_at": _iso(started),
            "ended_at": None,
            "duration_s": None,
            "samples": [],
            "events": [],
            "final": None,
        }
        stamp = started.astimezone().strftime("%Y-%m-%d_%H%M")
        self.path = os.path.join(self.log_dir, f"{stamp}_{gid[:8]}.json")

    def _find_resumable(self, clock):
        """The newest live game file written within RESUME_WINDOW whose clock is not ahead of this one."""
        files = sorted(glob.glob(os.path.join(self.log_dir, "*.json")), key=os.path.getmtime, reverse=True)
        if not files or time.time() - os.path.getmtime(files[0]) > RESUME_WINDOW:
            return None
        try:
            with open(files[0]) as f:
                row = json.load(f)
        except (OSError, ValueError):
            return None
        last = row["samples"][-1][0] if row.get("samples") else 0
        if row.get("status") != "live" or last > clock:
            return None
        row.pop("uploaded", None)
        return files[0], row

    def _end(self):
        game, self.game = self.game, None
        last_clock = self.last_clock or 0
        post, self.pending_post = self.pending_post, None
        if last_clock < MIN_GAME:
            for p in (self.path, self._csv_path()):
                if p and os.path.exists(p):
                    os.remove(p)
            self.path = None
            return None
        game.update({
            "status": "final",
            "ended_at": _iso(datetime.now(timezone.utc)),
            "duration_s": last_clock,
            "final": self._final(last_clock),
        })
        if post:
            _merge_post(game, *post)
        self.game = game
        self._save(None)
        self.last_final_path = self.path
        self.game, self.path = None, None
        return "ended"

    # ---------- post-match screen (icon_match.py) ----------

    def attach_postgame(self, by_row, duration=None):
        """Add the post-match table ({"blue-1": {"hero", "itemNames", "name", "k", "d", "a", "gold"}} and
        its duration in seconds) to the last finished game and upload it again. "waiting": the game
        hasn't ended yet, they are added when it does."""
        if self.game is not None:
            self.pending_post = (by_row, duration)
            return "waiting"
        row = self._last_final()
        if row is None:
            return "dropped"
        _merge_post(row, by_row, duration)
        with getattr(self.uploader, "lock", None) or contextlib.nullcontext():
            _write_atomic(self.last_final_path, lambda f: json.dump({**row, "uploaded": False}, f))
        if self.uploader:
            self.uploader.push(row, self.last_final_path)
        return "attached"

    def last_final_portraits(self):
        """{"blue-1": portrait data URL} of the last finished game ({} if none)."""
        row = self._last_final()
        players = (row or {}).get("final", {}).get("players", {})
        return {k: p["portrait"] for k, p in players.items() if p.get("portrait")}

    def _last_final(self):
        if not self.last_final_path:
            return None
        try:
            with open(self.last_final_path) as f:
                row = json.load(f)
        except (OSError, ValueError):
            return None
        row.pop("uploaded", None)
        return row if row.get("final") else None

    # ---------- data ----------

    def _events(self, clock, team):
        if self.last_team is not None:
            for side in ("blue", "red"):
                for kind in ("tower", "lord"):
                    old, new = self.last_team.get(side, {}).get(kind), team.get(side, {}).get(kind)
                    if isinstance(old, int) and isinstance(new, int) and new > old:
                        gold = team[side].get("gold")
                        self.game["events"].extend(
                            {"clock": clock, "side": side, "kind": kind, "teamGold": gold} for _ in range(new - old))
        self.last_team = {side: dict(team.get(side, {})) for side in ("blue", "red")}

    def _sample(self, clock, team, values):
        b, r = team.get("blue", {}), team.get("red", {})
        row = [clock, b.get("gold"), r.get("gold"), b.get("kills"), r.get("kills"),
               b.get("tower"), r.get("tower"), b.get("lord"), r.get("lord")]
        for key in ROW_KEYS:
            row.extend(values.get(key, {}).get(s) for s in PLAYER_STATS)
        return row

    def _final(self, clock):
        players = {}
        for key in ROW_KEYS:
            vals = self.last_values.get(key, {})
            players[key] = {
                **{s: vals.get(s) for s in PLAYER_STATS},
                "name": vals.get("name"),  # as read off the side list, None if never read
                "portrait": self.last_crops.get(f"{key}-portrait"),
                "items": [self.last_crops.get(f"{key}-item-{i}") for i in range(1, 7)],
            }
        return {"clock": clock, "teams": self.last_team, "players": players}

    # ---------- files ----------

    def _csv_path(self):
        return self.path[:-5] + ".csv" if self.path else None

    def _save(self, now):
        if now is not None:
            self.last_write = now
        if self.game["tournament_id"] is None:
            self.game["tournament_id"] = self.tournament_fn()
        row = dict(self.game)

        def write_csv(f):
            w = csv.writer(f)
            w.writerow(CSV_HEADER)
            w.writerows(row["samples"])
        # the uploader marks files uploaded from its own thread: never both at once
        with getattr(self.uploader, "lock", None) or contextlib.nullcontext():
            _write_atomic(self.path, lambda f: json.dump({**row, "uploaded": False}, f))
            _write_atomic(self._csv_path(), write_csv)
        if self.uploader:
            self.uploader.push(row, self.path)

    def flush(self, now):
        """Write (and push) the running game now, e.g. when the bot stops."""
        if self.game is not None:
            self._save(now)

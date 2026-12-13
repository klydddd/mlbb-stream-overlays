"""
Minimal Supabase client for the game recorder (stdlib urllib, no new dependency).

Same project and publishable key as frontend/js/heroStatsApi.js: the key lives in both
places, so change both together. Row Level Security on game_timelines allows read,
insert and update (backend/sql/game_timelines.sql).
"""

import glob
import json
import os
import threading
import urllib.error
import urllib.request

SUPABASE_URL = "https://yuizoxltxussbzmcipvi.supabase.co"
SUPABASE_KEY = "sb_publishable_RD8jt8IbUoIeK5OEyKeOgw_Ur4ceIYe"  # also in frontend/js/heroStatsApi.js


def request(method, path, body=None, prefer=None, timeout=8):
    """One PostgREST call. Returns the parsed JSON (None for an empty body);
    raises RuntimeError on a non-2xx answer or a network error."""
    headers = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"{SUPABASE_URL}/rest/v1/{path}", data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            text = res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Supabase {method} {path}: {e.code} {e.read().decode('utf-8', 'replace')[:300]}") from e
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Supabase {method} {path}: {e}") from e
    return json.loads(text) if text else None


def active_tournament_id():
    """The controller's active tournament, or None (also on any failure)."""
    try:
        rows = request("GET", "settings?select=active_tournament_id&id=eq.1")
        return (rows or [{}])[0].get("active_tournament_id")
    except Exception:
        return None


def upsert_timeline(row):
    body = {k: v for k, v in row.items() if k != "uploaded"}
    request("POST", "game_timelines?on_conflict=id", body, prefer="resolution=merge-duplicates,return=minimal")


def _same_row(a, b):
    strip = lambda r: json.dumps({k: v for k, v in r.items() if k != "uploaded"}, sort_keys=True)
    return strip(a) == strip(b)


class Uploader:
    """Sends game rows and marks their local JSON files `"uploaded": true`.

    A failed send leaves the file `"uploaded": false`; after any later success (and on
    flush_pending at bot start) every final game still not uploaded is sent again, so a
    game recorded with no internet reaches Supabase once the venue is back online.
    With background=True sends run on one worker thread, keeping only the newest row per
    game, so the read loop never waits on the network.
    """

    def __init__(self, log_dir, send=upsert_timeline, background=True, on_sent=None):
        self.log_dir = log_dir
        self.send = send
        self.on_sent = on_sent  # called with each final row once it is in Supabase
        self.lock = threading.Lock()  # held while a game file is written (GameRecorder) or marked
        self._pending = {}
        self._cond = threading.Condition()
        self._busy = False
        if background:
            threading.Thread(target=self._worker, daemon=True).start()
        self.background = background

    def push(self, row, path):
        if not self.background:
            self._send_one(row, path)
            return
        with self._cond:
            self._pending[row["id"]] = (row, path)
            self._cond.notify()

    def close(self, timeout=10.0):
        """Wait (up to timeout) for queued sends, e.g. before the bot exits."""
        with self._cond:
            self._cond.wait_for(lambda: not self._pending and not self._busy, timeout)

    def _worker(self):
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._pending)
                _, (row, path) = self._pending.popitem()
                self._busy = True
            try:
                self._send_one(row, path)
            finally:
                with self._cond:
                    self._busy = False
                    self._cond.notify_all()

    def _send_one(self, row, path, retry_others=True):
        try:
            self.send({k: v for k, v in row.items() if k != "uploaded"})
        except Exception as e:
            print(f"Upload failed (kept locally, retried later): {e}")
            return False
        self._mark(path, row)
        if self.on_sent and row.get("status") == "final":
            self.on_sent(row)
        if retry_others:
            self.flush_pending()
        return True

    def _mark(self, path, row):
        """Set uploaded: true, unless the file has changed since this row was sent."""
        with self.lock:
            try:
                with open(path) as f:
                    on_disk = json.load(f)
            except (OSError, ValueError):
                return
            if not _same_row(on_disk, row):
                return  # a newer version is on disk; its own push will mark it
            tmp = path + ".tmp"
            with open(tmp, "w") as f:
                json.dump({**on_disk, "uploaded": True}, f)
            os.replace(tmp, path)

    def flush_pending(self):
        """Send every final game file still marked not uploaded. Returns how many were sent."""
        sent = 0
        for path in sorted(glob.glob(os.path.join(self.log_dir, "*.json"))):
            try:
                with open(path) as f:
                    row = json.load(f)
            except (OSError, ValueError):
                continue
            if row.get("uploaded") is False and row.get("status") == "final":
                if self._send_one(row, path, retry_others=False):
                    sent += 1
                else:
                    break  # still offline: try again after the next success
        return sent

"""
Player stats reader: pure helpers for ingame_stats_bot.py's per-player regions
(gold, KDA, portrait and items of all 10 players, plus the game clock).
No capture or WebSocket code here, so it can be tested on its own.
"""

import re


def parse_kda(text):
    """'2/1/3' -> (2, 1, 3); anything else -> None."""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{1,2})", text or "")
    return tuple(int(g) for g in m.groups()) if m else None


def parse_clock(text):
    """'09:02' -> 542 seconds. The reader keeps only a colon's lower dot, so '09.02' counts too."""
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", text or "")
    if not m or int(m.group(2)) >= 60:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))

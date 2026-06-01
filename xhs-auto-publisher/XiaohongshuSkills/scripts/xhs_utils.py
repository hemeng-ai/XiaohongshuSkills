"""
xiaohongshu publish utilities.

Common helpers and exception types shared across CDP modules.
"""
import math


# ---------------------------------------------------------------------------
# Xiaohongshu title length calculation
# XHS counts CJK/full-width chars as 1, ASCII/half-width chars as 0.5.
# ---------------------------------------------------------------------------

def xhs_title_length(title: str) -> int:
    """Calculate title length the way Xiaohongshu does.

    CJK / full-width characters count as 1, ASCII / half-width as 0.5.
    Result is rounded up (ceil).
    """
    length = sum(1 if ord(c) > 127 else 0.5 for c in title)
    return math.ceil(length)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class CDPError(Exception):
    """Error communicating with Chrome via CDP."""

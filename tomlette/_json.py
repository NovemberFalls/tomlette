"""JSON-type coercion helpers for tomlette."""

from __future__ import annotations

import datetime
import math


def to_jsonable(value: object) -> object:
    """Convert a value into a JSON-compatible type.

    Handles:
      - datetime.datetime / datetime.date / datetime.time  → isoformat() str
      - float('inf'), float('-inf'), float('nan')          → "inf", "-inf", "nan"
      - dict / list                                        → recurse
      - everything else                                    → unchanged

    ``bool`` is left alone (it is natively JSON-compatible).
    ``datetime.datetime`` is checked before ``datetime.date`` because
    ``datetime`` is a subclass of ``date``.
    """
    # --- datetime checks (datetime must precede date) ---
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, datetime.time):
        return value.isoformat()

    # --- float sentinel values ---
    if isinstance(value, float):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        if math.isnan(value):
            return "nan"

    # --- recursive containers ---
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]

    # --- everything else (including bool, int, str, bytes, etc.) ---
    return value

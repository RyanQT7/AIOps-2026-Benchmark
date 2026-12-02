"""Small numeric helpers used by the public telemetry adapter."""
from __future__ import annotations
import math, statistics
from typing import Iterable
from array import array
from pathlib import Path
from datetime import datetime, timedelta, timezone
def finite(value: float) -> bool:
    return math.isfinite(value)


def number(value: str | None) -> float | None:
    if value is None or value == "" or value in {"\\N", "NULL", "null", "NaN", "nan"}:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if finite(result) else None


def median(values: Iterable[float], default: float = 0.0) -> float:
    vals = [v for v in values if finite(v)]
    return statistics.median(vals) if vals else default


def mad(values: Iterable[float], center: float | None = None, default: float = 0.0) -> float:
    vals = [v for v in values if finite(v)]
    if not vals:
        return default
    c = median(vals) if center is None else center
    return median((abs(v - c) for v in vals), default=default)


def percentile(values: Iterable[float], p: float, default: float = 0.0) -> float:
    vals = sorted(v for v in values if finite(v))
    if not vals:
        return default
    return vals[min(len(vals) - 1, max(0, int((len(vals) - 1) * p)))]


def canonical(city: str, node: str) -> str:
    return f"{city}-{node}"


def role_of(entity: str) -> str:
    return entity.split("-", 1)[1]

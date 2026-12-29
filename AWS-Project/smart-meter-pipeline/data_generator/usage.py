"""Shared by the history generator and the stream simulator, so live days follow the same pattern."""
import math
from datetime import date

BASE_KWH = {"Flat": 5.5, "Terraced": 7.5, "Semi-detached": 9.0, "Detached": 11.0}


def day_factor(day: date) -> float:
    """UK homes use more electricity in winter (peak mid January) and a little more at weekends."""
    season = 1 + 0.2 * math.cos(2 * math.pi * (day.timetuple().tm_yday - 15) / 365)
    return season * (1.08 if day.weekday() >= 5 else 1.0)

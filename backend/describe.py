"""Works out the facts about a chart.

No AI in this file. Every number comes straight from the extracted data, so the
summary can't make anything up.
"""

import re
from typing import Literal, Optional

from pydantic import BaseModel

from schema import ChartData, Number, Point, Series, XValue

Trend = Literal["rising", "falling", "flat", "mixed", "none"]

# If the whole series moves less than this share of its size, call it flat.
FLAT_SHARE = 0.02
# The trend line has to climb or drop by at least this share of the data's range
# to count as rising or falling. Below it, the data goes up and down: "mixed".
TREND_SHARE = 0.5

TIME_WORDS = re.compile(
    r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
    r"|january|february|march|april|june|july|august|september|october|november|december"
    r"|mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun"
    r"|monday|tuesday|wednesday|thursday|friday|saturday|sunday"
    r"|spring|summer|fall|autumn|winter"
    r"|q[1-4]|(week|day|month|year|quarter|hour|grade) ?\d+)\b",
    re.IGNORECASE,
)
# "2019", "2019-04", "4/12", "10:30", "12 AM", "1990s"
DATE_LIKE = re.compile(r"^\d+([-/:.]\d+)*\s?(s|am|pm)?$", re.IGNORECASE)


class Extreme(BaseModel):
    x: XValue
    y: Number
    also_at: list[XValue] = []  # other points with exactly the same value


class SeriesStats(BaseModel):
    name: str
    count: int
    max: Extreme
    min: Extreme
    first: Point
    last: Point
    change_pct: Optional[float]  # None when a percentage would be meaningless
    trend: Trend


def is_ordered(chart_type: str, points: list[Point]) -> bool:
    """Does moving left to right mean anything?

    Months and years have an order. A bar chart of states doesn't, so saying it
    "rises from Texas to Ohio" would be nonsense.
    """
    if chart_type in ("line", "scatter"):
        return True
    if chart_type != "bar":
        return False
    return all(
        not isinstance(p.x, str) or TIME_WORDS.match(p.x) or DATE_LIKE.match(p.x)
        for p in points
    )


def slope(xs: list[float], ys: list[float]) -> float:
    """Slope of the straight line that fits the points best (least squares)."""
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    if spread == 0:
        return 0.0
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / spread


def find_trend(points: list[Point]) -> Trend:
    if len(points) < 2:
        return "none"

    ys = [p.y for p in points]
    data_range = max(ys) - min(ys)
    if data_range <= FLAT_SHARE * max(abs(y) for y in ys):
        return "flat"

    # Use real x positions when there are some, so uneven gaps count properly.
    if any(isinstance(p.x, str) for p in points):
        xs = list(range(len(points)))
    else:
        xs = [p.x for p in points]

    # How far the fitted line moves over the whole chart, against the data's range.
    strength = slope(xs, ys) * (max(xs) - min(xs)) / data_range
    if strength >= TREND_SHARE:
        return "rising"
    if strength <= -TREND_SHARE:
        return "falling"
    return "mixed"


def percent_change(first: float, last: float) -> Optional[float]:
    # Percent change from zero or a negative number is undefined or misleading.
    if first <= 0:
        return None
    return round((last - first) / first * 100, 1)


def _extreme(points: list[Point], value: float) -> Extreme:
    at = [p.x for p in points if p.y == value]
    return Extreme(x=at[0], y=value, also_at=at[1:])


def series_stats(chart_type: str, series: Series) -> SeriesStats:
    points = series.points
    if chart_type == "scatter" and not any(isinstance(p.x, str) for p in points):
        points = sorted(points, key=lambda p: p.x)

    ordered = is_ordered(chart_type, points)
    first, last = points[0], points[-1]
    # One scatter dot vs. another isn't a "change", so only lines and ordered bars.
    has_change = ordered and chart_type != "scatter" and len(points) > 1

    return SeriesStats(
        name=series.name,
        count=len(points),
        max=_extreme(points, max(p.y for p in points)),
        min=_extreme(points, min(p.y for p in points)),
        first=first,
        last=last,
        change_pct=percent_change(first.y, last.y) if has_change else None,
        trend=find_trend(points) if ordered else "none",
    )


def chart_stats(chart: ChartData) -> list[SeriesStats]:
    """Facts for every series, in the same order as the chart."""
    return [series_stats(chart.chart_type, s) for s in chart.series]

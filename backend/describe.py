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


def left_to_right(chart_type: str, points: list[Point]) -> list[Point]:
    """Scatter points can arrive in any order, so line them up by x."""
    if chart_type == "scatter" and not any(isinstance(p.x, str) for p in points):
        return sorted(points, key=lambda p: p.x)
    return points


def sort_points(chart: ChartData) -> ChartData:
    series = [
        s.model_copy(update={"points": left_to_right(chart.chart_type, s.points)})
        for s in chart.series
    ]
    return chart.model_copy(update={"series": series})


def series_stats(chart_type: str, series: Series) -> SeriesStats:
    points = left_to_right(chart_type, series.points)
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


# ---- Turning the facts into sentences ----

TYPE_NAMES = {
    "bar": "Bar chart",
    "line": "Line chart",
    "scatter": "Scatter plot",
    "pie": "Pie chart",
    "other": "Chart",
}
# One and many, for "1 dollar" and "5 dollars".
CURRENCY = {
    "$": ("dollar", "dollars"),
    "usd": ("dollar", "dollars"),
    "€": ("euro", "euros"),
    "£": ("pound", "pounds"),
}
UNIT_WORDS = {
    "%": ("percent", "percent"),
    "°f": ("degree Fahrenheit", "degrees Fahrenheit"),
    "°c": ("degree Celsius", "degrees Celsius"),
    "°": ("degree", "degrees"),
    "‰": ("per thousand", "per thousand"),
    "in": ("inch", "inches"),
}
# A percent change of a temperature or of a percentage confuses people
# ("up 3 percent" from 62 to 64 degrees), so speak the plain difference.
PLAIN_DIFFERENCE_UNITS = {"%", "°f", "°c", "°", "percent"}

SCALES = {
    "k": "thousand",
    "thousand": "thousand",
    "thousands": "thousand",
    "m": "million",
    "million": "million",
    "millions": "million",
    "b": "billion",
    "bn": "billion",
    "billion": "billion",
    "billions": "billion",
    "trillion": "trillion",
    "trillions": "trillion",
}

LOW_CONFIDENCE = "This chart was hard to read, so some values may be off."
MAX_SERIES_SPOKEN = 4


def say_number(value: float) -> str:
    """42000 -> "42,000". Keeps small decimals like 0.0042 instead of "0"."""
    if value == 0:
        return "0"
    if abs(value) >= 1:
        text = f"{value:,.2f}"
    else:
        text = f"{value:.10f}" if abs(value) >= 1e-6 else f"{value:.3g}"
        if "e" in text:
            return text
        # Keep three meaningful digits after the leading zeros.
        digits = text.split(".")[1]
        zeros = len(digits) - len(digits.lstrip("0"))
        text = f"{value:.{zeros + 3}f}"
    text = text.rstrip("0").rstrip(".")
    # Screen readers often skip a bare "-".
    return text.replace("-", "minus ")


def say_value(value: float, unit: str) -> str:
    """A value with its unit in words: (5, "$") -> "5 dollars"."""
    number = say_number(value)
    unit = unit.strip()
    if not unit:
        return number

    # "$ millions" and "$M" are a currency plus a scale.
    for symbol, names in CURRENCY.items():
        if unit.lower().startswith(symbol):
            rest = unit[len(symbol) :].strip(" ()").lower()
            if rest in SCALES:
                return f"{number} {SCALES[rest]} {names[1]}"
            if not rest:
                return f"{number} {names[0] if value == 1 else names[1]}"

    if unit == "m":  # a small m is meters; a capital M or "$m" is millions
        return f"{number} {'meter' if value == 1 else 'meters'}"
    if unit.lower() in UNIT_WORDS:
        one, many = UNIT_WORDS[unit.lower()]
        return f"{number} {one if value == 1 else many}"
    return f"{number} {SCALES.get(unit.lower(), unit)}"


def say_x(x: XValue) -> str:
    if isinstance(x, str):
        return x
    # Years must not get a comma: "2019", never "2,019".
    if float(x).is_integer() and 1000 <= x <= 2999:
        return str(int(x))
    return say_number(x)


def join(items: list[str]) -> str:
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


WEEKDAY = re.compile(r"^(mon|tue|wed|thu|fri|sat|sun)", re.IGNORECASE)


def preposition(x: XValue, x_label: str) -> str:
    """The words that sound right before an x value.

    "in March", "on Monday", "for Texas", "at Distance 5".
    """
    if isinstance(x, str):
        if TIME_WORDS.match(x):
            return "on" if WEEKDAY.match(x) else "in"
        return "in" if re.match(r"^(19|20)\d\ds?$", x) else "for"
    if say_x(x) == str(int(x)) and 1000 <= x <= 2999:
        return "in"
    return f"at {x_label}" if x_label else "at"


def say_place(x: XValue, x_label: str) -> str:
    return f"{preposition(x, x_label)} {say_x(x)}"


def say_places(extreme: Extreme, x_label: str) -> str:
    first = say_place(extreme.x, x_label)
    others = [say_x(x) for x in extreme.also_at]
    if len(others) > 2:
        return f"{first} and {len(others)} other points"
    return join([first, *others])


def say_change(stats: SeriesStats, unit: str) -> str:
    """ ", up 50 percent" or ", up 2 degrees". Empty if there's nothing to say."""
    difference = stats.last.y - stats.first.y
    if difference == 0:
        return ""
    direction = "up" if difference > 0 else "down"
    if stats.change_pct is None or unit.strip().lower() in PLAIN_DIFFERENCE_UNITS:
        amount = say_value(abs(difference), unit)
        if unit.strip().lower() in ("%", "percent"):
            amount = f"{say_number(abs(difference))} percentage points"
        return f", {direction} {amount}"
    if stats.change_pct == 0:
        return ""
    return f", {direction} {say_number(abs(stats.change_pct))} percent"


TREND_SENTENCES = {
    "rising": "Overall it goes up.",
    "falling": "Overall it goes down.",
    "flat": "It stays about the same throughout.",
    "mixed": "It goes up and down, with no single overall direction.",
}


def describe_series(chart: ChartData, stats: SeriesStats, short: bool) -> str:
    unit = chart.y_unit
    label = chart.x_label
    if stats.count == 1:
        where = say_place(stats.max.x, label)
        return f"There is one point, {say_value(stats.max.y, unit)} {where}."
    if stats.max.y == stats.min.y:
        return f"All {stats.count} values are {say_value(stats.max.y, unit)}."

    parts = []
    ordered = stats.trend != "none"
    if ordered and chart.chart_type != "scatter" and not short:
        parts.append(
            f"It starts at {say_value(stats.first.y, unit)} {say_place(stats.first.x, label)} "
            f"and ends at {say_value(stats.last.y, unit)} {say_place(stats.last.x, label)}"
            f"{say_change(stats, unit)}."
        )
    parts.append(
        f"The highest value is {say_value(stats.max.y, unit)} {say_places(stats.max, label)}, "
        f"and the lowest is {say_value(stats.min.y, unit)} {say_places(stats.min, label)}."
    )
    if ordered:
        parts.append(TREND_SENTENCES[stats.trend])
    return " ".join(parts)


def introduce(chart: ChartData) -> str:
    """What kind of chart it is, read aloud before the tones play.

    Says so first if the chart was hard to read, so nobody trusts the tones more
    than they should.
    """
    title = chart.title.rstrip(".")
    opening = TYPE_NAMES[chart.chart_type] + (f" titled {title}" if title else "")

    labels = []
    if chart.x_label:
        labels.append(f"{chart.x_label} along the bottom")
    if chart.y_label:
        labels.append(f"{chart.y_label} up the side")
    if labels and chart.chart_type != "pie":
        opening += f", with {join(labels)}"
    opening += "."
    return f"{LOW_CONFIDENCE} {opening}" if chart.confidence == "low" else opening


def summarize(chart: ChartData, stats: list[SeriesStats], short: bool = False) -> str:
    """The whole description. It always starts with the introduction.

    The short version leaves out the start, the end and the change between them.
    """
    parts = [introduce(chart)]

    if len(stats) == 1:
        parts.append(describe_series(chart, stats[0], short))
        return " ".join(parts)

    names = [s.name or f"Series {i}" for i, s in enumerate(stats, start=1)]
    shown = min(len(stats), MAX_SERIES_SPOKEN)
    if shown == len(stats):
        parts.append(f"It compares {len(stats)} series: {join(names)}.")
    else:
        parts.append(f"It compares {len(stats)} series. Here are the first {shown}.")
    for name, s in list(zip(names, stats))[:shown]:
        parts.append(f"{name}: {describe_series(chart, s, short)}")
    return " ".join(parts)


def spoken_points(chart: ChartData) -> list[list[str]]:
    """What to say at each point, like "March: 42,000 dollars", for every series.

    The extension reads these out as they are, so the rules for numbers and units
    only live here.
    """
    return [
        [f"{say_x(p.x)}: {say_value(p.y, chart.y_unit)}" for p in s.points]
        for s in chart.series
    ]

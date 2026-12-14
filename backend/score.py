"""Compares an extracted chart with the right answer."""

from pydantic import BaseModel

from describe import say_x
from schema import ChartData

# A value counts as right if it's within 5% of the chart's full range. That's
# about as well as a sighted person can read between gridlines.
TOLERANCE = 0.05
# A chart counts as read well if at least this share of its points are right.
PASS_SHARE = 0.9


class Score(BaseModel):
    right: int
    total: int
    problems: list[str]

    @property
    def passed(self) -> bool:
        return self.right >= PASS_SHARE * self.total


def _same_x(a, b) -> bool:
    return say_x(a).strip().lower() == say_x(b).strip().lower()


def score(found: ChartData, answer: ChartData) -> Score:
    problems = []
    if found.chart_type != answer.chart_type:
        problems.append(f"type is {found.chart_type}, should be {answer.chart_type}")
    if len(found.series) != len(answer.series):
        problems.append(f"{len(found.series)} series, should be {len(answer.series)}")

    values = [p.y for s in answer.series for p in s.points]
    allowed = TOLERANCE * ((max(values) - min(values)) or abs(values[0]) or 1)

    by_name = {s.name.strip().lower(): s for s in found.series}
    right = total = 0
    for i, wanted in enumerate(answer.series):
        # Match by name, since the legend order can differ. Names only matter
        # when there's more than one series.
        series = by_name.get(wanted.name.strip().lower())
        if series is None and len(answer.series) == 1:
            series = found.series[0]
        points = series.points if series else []
        name = wanted.name or f"series {i + 1}"
        if series is None:
            problems.append(f"{name} is missing")
        elif len(points) != len(wanted.points):
            problems.append(f"{name} has {len(points)} points, not {len(wanted.points)}")

        # Extra points count against the score too, not just missing ones.
        total += max(len(points), len(wanted.points))
        for got, want in zip(points, wanted.points):
            if _same_x(got.x, want.x) and abs(got.y - want.y) <= allowed:
                right += 1
            else:
                problems.append(f"{name}: read {got.x}={got.y}, should be {want.x}={want.y}")
    return Score(right=right, total=total, problems=problems)

import pytest

from describe import is_ordered, percent_change, series_stats, slope
from schema import Series


def make(ys, xs=None):
    xs = xs or [f"p{i}" for i in range(len(ys))]
    return Series(points=[{"x": x, "y": y} for x, y in zip(xs, ys)])


def stats(ys, xs=None, chart_type="line"):
    return series_stats(chart_type, make(ys, xs))


def test_high_low_first_last():
    s = stats([62, 97, 50, 64], ["Jan", "Aug", "Nov", "Dec"])
    assert (s.max.x, s.max.y) == ("Aug", 97)
    assert (s.min.x, s.min.y) == ("Nov", 50)
    assert (s.first.y, s.last.y, s.count) == (62, 64, 4)


def test_ties_are_all_reported():
    s = stats([5, 9, 9, 1], ["a", "b", "c", "d"])
    assert s.max.x == "b"
    assert s.max.also_at == ["c"]


def test_slope_matches_a_known_line():
    assert slope([0, 1, 2, 3], [1, 3, 5, 7]) == pytest.approx(2)
    assert slope([4, 4], [1, 9]) == 0


@pytest.mark.parametrize(
    "ys, trend",
    [
        ([1, 2, 3, 4], "rising"),
        ([9, 7, 8, 3, 1], "falling"),
        ([-9, -5, -1], "rising"),
        ([100, 100, 100], "flat"),
        ([0, 0, 0], "flat"),
        ([100, 101, 100, 101], "flat"),
        ([62, 70, 85, 97, 84, 70, 64], "mixed"),
        ([5], "none"),
    ],
)
def test_trend(ys, trend):
    assert stats(ys).trend == trend


def test_trend_uses_real_x_positions():
    # By index this looks like a dip and recovery. On the real x-axis the low
    # points sit close together at the start, so the series climbs.
    assert stats([4, 0, 1, 10], [0, 1, 2, 50]).trend == "rising"


def test_unordered_bars_have_no_trend_or_change():
    s = stats([10, 20, 30], ["Texas", "Ohio", "Maine"], "bar")
    assert s.trend == "none"
    assert s.change_pct is None


@pytest.mark.parametrize(
    "labels, ordered",
    [
        (["Jan", "Feb"], True),
        ([2019, 2020], True),
        (["2019", "2020"], True),
        (["Q1 2024", "Q2 2024"], True),
        (["Week 1", "Week 2"], True),
        (["Mark", "June"], False),
        (["Texas", "Ohio"], False),
        (["Marketing", "Sales"], False),
    ],
)
def test_which_bar_labels_have_an_order(labels, ordered):
    assert is_ordered("bar", make([1] * len(labels), labels).points) is ordered


def test_scatter_is_sorted_by_x_and_has_no_change():
    s = stats([30, 10, 20], [3, 1, 2], "scatter")
    assert (s.first.x, s.last.x) == (1, 3)
    assert s.trend == "rising"
    assert s.change_pct is None


@pytest.mark.parametrize(
    "first, last, expected",
    [(50, 75, 50.0), (80, 20, -75.0), (0, 10, None), (-5, 5, None)],
)
def test_percent_change(first, last, expected):
    assert percent_change(first, last) == expected

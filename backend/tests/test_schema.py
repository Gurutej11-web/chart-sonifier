import copy

import pytest
from pydantic import ValidationError

from schema import ChartData

AUSTIN = {
    "chart_type": "line",
    "title": "Monthly temperature in Austin",
    "x_label": "Month",
    "y_label": "Average high",
    "y_unit": "°F",
    "series": [
        {"name": "2026", "points": [{"x": "Jan", "y": 62}, {"x": "Feb", "y": 66.5}]}
    ],
    "confidence": "high",
    "notes": "",
}


def chart_with(**changes):
    return {**copy.deepcopy(AUSTIN), **changes}


def chart_with_point(x, y):
    return chart_with(series=[{"name": "", "points": [{"x": x, "y": y}]}])


def test_valid_chart_keeps_its_values():
    chart = ChartData.model_validate(AUSTIN)
    assert chart.series[0].points[0].x == "Jan"
    assert chart.series[0].points[1].y == 66.5


@pytest.mark.parametrize("x", ["Texas", 2019, 3.5])
def test_x_can_be_text_or_a_number_and_keeps_its_type(x):
    point = ChartData.model_validate(chart_with_point(x, 1)).series[0].points[0]
    assert point.x == x
    assert type(point.x) is type(x)


@pytest.mark.parametrize(
    "y", ["42,000", "62", "$5", None, True, float("nan"), float("inf")]
)
def test_y_must_be_a_real_number(y):
    with pytest.raises(ValidationError):
        ChartData.model_validate(chart_with_point("Jan", y))


@pytest.mark.parametrize(
    "changes",
    [
        {"series": []},
        {"series": [{"name": "empty", "points": []}]},
        {"chart_type": "donut"},
        {"confidence": "very sure"},
        {"surprise": 1},
    ],
)
def test_bad_charts_are_rejected(changes):
    with pytest.raises(ValidationError):
        ChartData.model_validate(chart_with(**changes))


def test_text_fields_can_be_left_out():
    minimal = {
        "chart_type": "bar",
        "series": [{"points": [{"x": "A", "y": 1}]}],
        "confidence": "low",
    }
    assert ChartData.model_validate(minimal).title == ""

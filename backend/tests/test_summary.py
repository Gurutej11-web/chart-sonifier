import pytest

from describe import (
    LOW_CONFIDENCE,
    chart_stats,
    say_number,
    say_place,
    say_value,
    say_x,
    summarize,
)
from schema import ChartData


def summary_of(series, **fields):
    data = {"chart_type": "line", "confidence": "high", **fields}
    data["series"] = [
        {"name": name, "points": [{"x": x, "y": y} for x, y in points]}
        for name, points in series.items()
    ]
    chart = ChartData.model_validate(data)
    return summarize(chart, chart_stats(chart))


@pytest.mark.parametrize(
    "value, spoken",
    [
        (42000, "42,000"),
        (3.50, "3.5"),
        (100, "100"),
        (1234567.891, "1,234,567.89"),
        (0, "0"),
        (-12, "minus 12"),
        (0.0042, "0.0042"),
        (0.1 + 0.2, "0.3"),
    ],
)
def test_numbers(value, spoken):
    assert say_number(value) == spoken


@pytest.mark.parametrize(
    "value, unit, spoken",
    [
        (5, "", "5"),
        (42000, "$", "42,000 dollars"),
        (1, "$", "1 dollar"),
        (3.2, "$ millions", "3.2 million dollars"),
        (3.2, "$M", "3.2 million dollars"),
        (97, "°F", "97 degrees Fahrenheit"),
        (12, "%", "12 percent"),
        (8, "millions", "8 million"),
        (30, "people", "30 people"),
    ],
)
def test_units(value, unit, spoken):
    assert say_value(value, unit) == spoken


def test_years_have_no_comma():
    assert say_x(2019) == "2019"
    assert say_x(2019.0) == "2019"
    assert say_x(12000) == "12,000"


def test_austin_example():
    text = summary_of(
        {"2026": [("Jan", 62), ("Apr", 80), ("Aug", 97), ("Oct", 82), ("Dec", 64)]},
        title="Monthly temperature in Austin",
        y_unit="°F",
    )
    assert text == (
        "Line chart titled Monthly temperature in Austin. "
        "It starts at 62 degrees Fahrenheit in Jan and ends at 64 degrees Fahrenheit "
        "in Dec, up 2 degrees Fahrenheit. "
        "The highest value is 97 degrees Fahrenheit in Aug, "
        "and the lowest is 62 degrees Fahrenheit in Jan. "
        "It goes up and down, with no single overall direction."
    )


def test_unordered_bars_never_mention_start_end_or_direction():
    text = summary_of(
        {"": [("Texas", 30), ("Ohio", 11), ("Maine", 1)]}, chart_type="bar"
    )
    assert "starts" not in text and "Overall" not in text
    assert "highest value is 30 for Texas" in text


def test_percentages_change_by_points():
    text = summary_of({"": [(2019, 10), (2020, 15)]}, y_unit="%")
    assert "up 5 percentage points" in text


def test_money_changes_by_percent():
    text = summary_of({"": [(2019, 200), (2020, 100)]}, y_unit="$")
    assert "down 50 percent" in text


def test_each_series_is_named():
    text = summary_of({"Cats": [(1, 1), (2, 5)], "Dogs": [(1, 9), (2, 2)]})
    assert "compares 2 series: Cats and Dogs" in text
    assert "Cats: It starts at 1" in text
    assert "Dogs: It starts at 9" in text


def test_many_series_are_cut_short_and_it_says_so():
    text = summary_of({f"S{i}": [(1, 1), (2, 2)] for i in range(6)})
    assert "compares 6 series. Here are the first 4." in text
    assert "S3:" in text and "S4:" not in text


def test_low_confidence_is_said_first():
    assert summary_of({"": [(1, 1), (2, 2)]}, confidence="low").startswith(LOW_CONFIDENCE)
    assert LOW_CONFIDENCE not in summary_of({"": [(1, 1), (2, 2)]}, confidence="high")


def test_flat_and_single_point():
    assert "All 3 values are 7." in summary_of({"": [(1, 7), (2, 7), (3, 7)]})
    assert "There is one point, 7 in Jan." in summary_of({"": [("Jan", 7)]})


@pytest.mark.parametrize(
    "x, label, spoken",
    [
        ("March", "Month", "in March"),
        ("Monday", "Day", "on Monday"),
        ("Texas", "State", "for Texas"),
        (2019, "Year", "in 2019"),
        ("2019", "Year", "in 2019"),
        (5, "Distance", "at Distance 5"),
        (2.5, "", "at 2.5"),
    ],
)
def test_places_sound_natural(x, label, spoken):
    assert say_place(x, label) == spoken


def test_tied_highs_are_all_named():
    text = summary_of({"": [("Jan", 9), ("Feb", 1), ("Mar", 9)]})
    assert "highest value is 9 in Jan and Mar" in text


def test_small_m_is_meters_but_dollar_m_is_millions():
    assert say_value(120, "m") == "120 meters"
    assert say_value(1, "m") == "1 meter"
    assert say_value(5, "M") == "5 million"
    assert say_value(5, "$m") == "5 million dollars"

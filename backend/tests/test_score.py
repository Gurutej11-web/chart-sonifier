from pathlib import Path

from schema import ChartData
from score import score

CHARTS = Path(__file__).parents[2] / "test_charts"


def load(name):
    return ChartData.model_validate_json((CHARTS / f"{name}.json").read_text("utf-8"))


def test_perfect_answer():
    answer = load("grouped_bar_energy")
    result = score(answer, answer)
    assert result.passed and result.right == result.total == 8
    assert result.problems == []


def test_small_misreads_are_fine_and_big_ones_are_not():
    answer, found = load("line_temperature"), load("line_temperature")
    found.series[0].points[0].y += 1.5  # range is 35, so 1.75 is allowed
    assert score(found, answer).right == 12
    found.series[0].points[1].y += 10
    result = score(found, answer)
    assert result.right == 11
    assert "read Feb=76, should be Feb=66" in result.problems[0]


def test_year_as_number_or_text_is_the_same():
    answer, found = load("grouped_bar_energy"), load("grouped_bar_energy")
    for series in found.series:
        for point in series.points:
            point.x = int(point.x)
    assert score(found, answer).passed


def test_legend_order_does_not_matter_but_swapped_values_do():
    answer, found = load("grouped_bar_energy"), load("grouped_bar_energy")
    found.series.reverse()
    assert score(found, answer).passed
    found.series[0].name, found.series[1].name = "Solar", "Coal"
    assert not score(found, answer).passed


def test_missing_series_and_points_fail():
    answer, found = load("multi_line_plants"), load("multi_line_plants")
    found.series.pop()
    assert not score(found, answer).passed
    short = load("scatter_study")
    short.series[0].points = short.series[0].points[:5]
    result = score(short, load("scatter_study"))
    assert (result.right, result.total) == (5, 8)

from pathlib import Path

import pytest

from describe import chart_stats, summarize
from schema import ChartData

ANSWERS = sorted((Path(__file__).parents[2] / "test_charts").glob("*.json"))


def test_there_are_sample_charts():
    assert len(ANSWERS) >= 5


@pytest.mark.parametrize("path", ANSWERS, ids=lambda p: p.stem)
def test_answer_files_are_valid_and_can_be_summarized(path):
    chart = ChartData.model_validate_json(path.read_text(encoding="utf-8"))
    assert chart.title in summarize(chart, chart_stats(chart))
    assert path.with_suffix(".png").exists()

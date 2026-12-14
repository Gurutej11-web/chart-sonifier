import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from classify import SURE, classify, prepare

CHARTS = sorted((Path(__file__).parents[2] / "test_charts").glob("*.png"))


@pytest.mark.parametrize("path", CHARTS, ids=lambda p: p.stem)
def test_knows_the_sample_charts(path):
    right = json.loads(path.with_suffix(".json").read_text("utf-8"))["chart_type"]
    assert classify(path.read_bytes()).label == right


def test_is_sure_that_noise_is_not_a_chart():
    noise = np.random.default_rng(0).integers(0, 255, (300, 400, 3), dtype=np.uint8)
    file = io.BytesIO()
    Image.fromarray(noise).save(file, "PNG")
    guess = classify(file.getvalue())
    assert guess.label == "not_a_chart" and guess.sureness >= SURE


def test_broken_images_give_no_guess():
    assert classify(b"not an image") is None
    assert classify(CHARTS[0].read_bytes()[:200]) is None


def test_see_through_pictures_go_on_white():
    assert (prepare(Image.new("RGBA", (50, 50), (0, 0, 0, 0))) == 255).all()

"""Runs our own small neural network, which tells chart types apart.

It was trained in training/train.py, on charts we generated ourselves. PyTorch is too
big for a free server, so this file does the network's math directly in NumPy.
"""

import io
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

LABELS = ["bar", "line", "scatter", "pie", "not_a_chart"]
SIZE = 128  # the network looks at a 128 x 128 picture
MAX_PIXELS = 40_000_000  # bigger images would need too much memory
SURE = 0.9  # only pass on a chart type if it's at least this sure
# Turning away a real chart is much worse than wasting a Gemini call, so saying "that's
# not a chart" takes more.
SURE_NOT_A_CHART = 0.97
MODEL_FILE = Path(__file__).parent / "chart_model.npz"


class Guess(BaseModel):
    label: str
    sureness: float  # 0 to 1


def prepare(image: Image.Image) -> np.ndarray:
    """Any picture -> a small square one, on white if it was see-through."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        background = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(background, image)
    return np.asarray(image.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BOX))


def convolve(x: np.ndarray, weights: np.ndarray, bias: np.ndarray) -> np.ndarray:
    """Slide 3x3 filters over the image, two pixels at a time."""
    padded = np.pad(x, ((0, 0), (1, 1), (1, 1)))
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(1, 2))
    windows = windows[:, ::2, ::2]  # channels, rows, columns, 3, 3
    out = np.tensordot(weights, windows, axes=([1, 2, 3], [0, 3, 4]))
    return out + bias[:, None, None]


def run_network(pixels: np.ndarray, model: dict) -> np.ndarray:
    """A prepared picture -> how likely each label is. The numbers add up to 1."""
    x = pixels.astype(np.float32).transpose(2, 0, 1) / 127.5 - 1
    for i in range(int(model["layers"])):
        x = np.maximum(convolve(x, model[f"weights{i}"], model[f"bias{i}"]), 0)
    # Each filter's average and strongest response, anywhere in the picture.
    features = np.concatenate([x.mean(axis=(1, 2)), x.max(axis=(1, 2))])
    scores = model["final_weights"] @ features + model["final_bias"]
    scores = np.exp(scores - scores.max())
    return scores / scores.sum()


_model: Optional[dict] = None


def load_model() -> Optional[dict]:
    global _model
    if _model is None and MODEL_FILE.exists():
        with np.load(MODEL_FILE) as file:
            _model = {name: file[name] for name in file.files}
    return _model


def classify(image: bytes) -> Optional[Guess]:
    """The network's best guess, or None if it can't look at this image."""
    model = load_model()
    if model is None:
        return None
    try:
        picture = Image.open(io.BytesIO(image))
        if picture.width * picture.height > MAX_PIXELS:
            return None
        chances = run_network(prepare(picture), model)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    best = int(chances.argmax())
    return Guess(label=LABELS[best], sureness=float(chances[best]))

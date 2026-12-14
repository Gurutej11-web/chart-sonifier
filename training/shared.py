"""Things the data generator and the trainer both need."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "training" / "data"
MODEL_FILE = ROOT / "backend" / "chart_model.npz"

sys.path.insert(0, str(ROOT / "backend"))

# Use the backend's own labels and image preparation, so the model sees exactly the
# same kind of input in training as it does in real use.
from classify import LABELS, SIZE, SURE_NOT_A_CHART, prepare  # noqa: E402, F401

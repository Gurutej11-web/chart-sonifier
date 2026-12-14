# The chart-type classifier

A small neural network that tells bar, line, scatter and pie charts from each other, and
from pictures that aren't charts. It runs before the vision model and does two jobs:

- If it's at least 90% sure a picture isn't a chart, the picture never goes to Gemini.
- If it's at least 90% sure of the chart type, it passes that on as a hint.

It has 4 layers of filters and takes up 600 KB. Training takes a few minutes on a laptop. The
backend runs it with plain NumPy, because PyTorch is too big for a free server.

## Data

- **Training:** 20,000 pictures, 4,000 of each kind, with 10% held back. The charts are
  drawn by matplotlib with random data, colors, fonts and layouts, and some are placed on
  slides or pages. The "not a chart" pictures are drawn landscapes, logos, tables, text
  and app screens, plus pieces of two sample photos from scikit-learn.
- **Testing:** 2,000 pictures and 400 slides drawn by different code, so the score doesn't
  just show that the model knows what matplotlib looks like.

## Results

| Test | Right |
| --- | --- |
| Held-back pictures, same style as training | 99.3% |
| Pictures drawn by other code | 94.3% |
| Charts inside slides, drawn by other code | 96.7% |

At the 90% cutoff, 0 of the 2,000 test charts were wrongly turned away.

**Weak spot:** pictures that aren't charts but look like them, such as a skyline (bars) or
a night sky (dots). It only got 74% of the test's non-charts right, and stopped 47% at the
cutoff. The rest go on to Gemini, which makes its own check. That's the safe way to be
wrong: it costs an API call, but doesn't keep a student from a real chart.

All the charts in these tests were drawn by code. It hasn't been measured on a set of real
charts from the web yet.

## Train it again

```bash
pip install -r training/requirements.txt
python training/make_data.py
python training/make_test.py
python training/train.py
```

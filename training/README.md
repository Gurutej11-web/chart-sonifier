# The chart-type classifier

A small neural network that tells bar, line, scatter and pie charts from each other, and
from pictures that aren't charts. It runs before the vision model and does two jobs:

- If it's at least 97% sure a picture isn't a chart, the picture never goes to Gemini.
- If it's at least 90% sure of the chart type, it passes that on as a hint. Gemini is told
  that the hint can be wrong.

It has 4 layers of filters and takes up 600 KB. Training takes a few minutes on a laptop. The
backend runs it with plain NumPy, because PyTorch is too big for a free server.

## Data

- **Training:** 20,000 pictures, 4,000 of each kind, with 10% held back. The charts are
  drawn by matplotlib with random data, colors, fonts and layouts, some in the style of news
  websites, and some placed on slides or pages. The "not a chart" pictures are drawn landscapes, logos, tables, text
  and app screens, plus pieces of two sample photos from scikit-learn.
- **Testing:** 2,000 pictures and 400 slides drawn by different code, so the score doesn't
  just show that the model knows what matplotlib looks like.

## Results

| Test | Type named correctly |
| --- | --- |
| Held-back pictures, same style as training | 99.0% of 2,000 |
| Pictures drawn by other code | 94.2% of 2,000 |
| Charts inside slides, drawn by other code | 96.5% of 400 |
| **Real charts from the web** | **73% of 48** |

The last row is the one that matters most. They're the bar, line and scatter charts that the
extension found on 22 pages the model wasn't trained or adjusted on, such as Wikipedia, NOAA
and Pew Research, with the types labeled by hand. Real charts are messier than generated
ones. Lines (22 of 25) and bars (10 of 12) did well, but scatter plots (3 of 11) often
didn't, especially with few dots or a trend line.

When it was at least 90% sure, its hint was right 20 times out of 21. When it isn't sure, it
gives no hint and Gemini works it out alone.

**Turning pictures away:** the first version used 90% for this too. On real pages that
turned away a photo of a hand-drawn chart from 1918, and almost a modern line chart. At
97%, it turned away none of the 60 charts on those 22 pages. Since the cutoff was picked
after seeing them, expect it to be a little worse on new ones. It still stops about a
quarter of photos and icons, and Gemini makes its own check on the rest.

## Train it again

```bash
pip install -r training/requirements.txt
python training/make_data.py
python training/make_test.py
python training/train.py
```

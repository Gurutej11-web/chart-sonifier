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
  websites, and some placed on slides or pages. The "not a chart" pictures are drawn
  landscapes, logos, tables, text and app screens, plus pieces of two sample photos from
  scikit-learn.
- **Testing:** 2,000 pictures and 400 slides drawn by different code, so the score doesn't
  just show that the model knows what matplotlib looks like.

## Results

| Test | Type named correctly |
| --- | --- |
| Held-back pictures, same style as training | 98.7% of 2,000 |
| Pictures drawn by other code | 94.2% of 2,000 |
| Charts inside slides, drawn by other code | 96.2% of 400 |
| **Real charts from the web** | **35 of 38 (92%)** |

The last row matters most. It took three rounds to get there:

1. I ran the extension on 23 real pages. The model was ready to turn away a real line chart,
   so I added the style that news websites use to the training pictures.
2. On 22 new pages it got 35 of 48 right (73%), and only 3 of 11 scatter plots. So I added
   scatter plots with few dots, trend lines, names next to dots, and several charts side by
   side.
3. On 21 more pages it got 35 of 38 right: 18 of 19 line charts, 5 of 5 bar charts and 12 of
   14 scatter plots. These charts were labeled before looking at the model's guesses, and
   nothing was changed afterwards.

This is a small test, and many of the charts come from the same few websites (Wikipedia, Our
World in Data, NOAA, OpenStax), so it could do worse on others. No pie charts turned up in
the last two rounds. The round 2 model got 33 of the same 38, so part of the jump from 73%
is that the last set was easier.

When it was at least 90% sure, its hint was right 17 times out of 17. When it isn't sure, it
gives no hint and Gemini works it out alone.

**Turning pictures away:** this needs 97%, because telling a student that a real chart isn't
one is the worst mistake it can make. It turned away none of the 53 charts in the last
round, though one cropped area chart came very close. It only stops about a third of photos
and icons, and Gemini makes its own check on the rest.

## Train it again

```bash
pip install -r training/requirements.txt
python training/make_data.py
python training/make_test.py
python training/train.py
```

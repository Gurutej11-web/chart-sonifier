# Chart Sonifier

**Listen to any chart, on any website.** Chart Sonifier is a Chrome extension that turns
charts into sound and speech, so blind and low-vision students can understand graphs on
their own.

To a screen reader, most charts are just "image" or "line graph". Chart Sonifier reads the
real numbers off the picture, plays them as rising and falling tones, and lets you explore
every point with the keyboard. The website doesn't have to do anything.

![A temperature chart with a Listen button in its corner. The chart player is open, with a typed question: When was it hottest?](docs/player.png)

Built solo for LaunchHacks V (December 2026).

**▶ Watch the demo video:** https://youtu.be/OADnFSZeCS4 (9 minutes, with a full demo at 2:51)

**Try it:** https://chart-sonifier.onrender.com/demo/

## What it does

- **Plays the chart.** Higher notes are higher values, and the sound moves from your left
  ear to your right ear.
- **Reads a summary** with the highest and lowest values, the change and the trend.
- **Lets you explore** every point and every line with the arrow keys.
- **Answers questions** like "When did solar pass coal?" or "What happened after 2022?",
  typed or spoken.
- **Opens the data as a table** that a screen reader can move through, or a CSV file. The
  chart is also redrawn next to the original, so a sighted teacher can check the reading.
- **Warns you** if the chart was hard to read, instead of sounding sure.

## How it works

```mermaid
flowchart LR
  A["Chart on a webpage"] --> B["Extension<br>finds it and copies the picture"]
  B --> C["Classifier<br>is it a chart, and what kind?"]
  C --> D["Gemini<br>reads the values"]
  D --> E["Python code<br>works out the facts"]
  E --> F["Extension<br>tones, speech and keys"]
```

1. The extension finds charts on the page: images, canvases and SVGs.
2. A small neural network I trained checks that it's a chart, and what kind.
   [How it was trained, and how well it does](training/README.md)
3. Gemini reads the values off the picture. **That's the only thing the AI does.** Its
   answer has to fit a strict format, or it's rejected.
4. Plain Python code works out the summary and answers questions. Every number comes from
   the chart's data, so nothing can be made up after the reading.
5. The extension turns the data into sound with the Web Audio API, and speaks with the
   browser's voice or the student's own screen reader.

**Built with:** JavaScript, Chrome Manifest V3, Web Audio API, Web Speech API, ARIA live
regions, Python, FastAPI, Pydantic, Gemini API, PyTorch, NumPy, matplotlib, Render, Adaption.

## Try it

1. Download this repo: **Code > Download ZIP** on GitHub, then unzip it.
2. Open `chrome://extensions` in Chrome and turn on **Developer mode**.
3. Click **Load unpacked** and choose the `extension` folder.
4. Open the practice page, https://chart-sonifier.onrender.com/demo/, and put your
   headphones on. Or try any website with charts.

**Use a screen reader?** Press **V** while a chart is open, or change **Voice** in the
extension's popup, to hear it in your screen reader's voice instead of the browser's.

The backend is on a free server that sleeps when nobody uses it. If the first chart takes
about a minute, that's the server waking up.

### Run the backend yourself

Needs Python 3.12 or newer and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env   # then add your Gemini key to this file
uvicorn app:app --app-dir backend
```

Then open the extension's popup, choose **For developers**, and enter
`http://localhost:8000`. The practice page is at http://localhost:8000/demo/.

## Using it

There are three ways to listen to a chart:

- Tab to its **Listen** button and press Enter
- Press **Alt+Shift+C** (Option+Shift+C on a Mac) for the focused or largest chart
- Right-click it and choose **Listen to this chart**

The chart player opens, says what the chart is, plays it, then reads the summary.

| Key | What it does |
| --- | --- |
| Space | Play, pause or carry on |
| Left / Right | Previous or next point: hear its tone, then its value |
| Home / End | First or last point |
| Up / Down | Switch between lines or bar colors, or pick all of them |
| S | Repeat the summary |
| Q | Ask a question |
| T | Open the data as a table |
| H | Hear all the keys |
| V | Switch between your screen reader's voice and the browser's voice |
| Escape | Stop and go back to where you were |

Lines play as one sliding sound and bars as separate notes. A bright tick marks the
highest point and a dull tick marks the lowest. Each line has its own instrument.

## Questions it understands

| Ask about | For example |
| --- | --- |
| One point | "What was it in March?" |
| High and low | "When was it highest?", "Top 3 states" |
| Part of the chart | "What happened after 2020?", "Average from May to August" |
| A limit | "Which months were above 90?" |
| Change | "When did it drop the fastest?", "Did coal fall every year?" |
| Two lines | "When did solar pass coal?", "Which days was Lab B hotter?" |
| Order | "Rank them from most to least" |
| Two at once | "What was it in 2020, and why did it drop?" |

It looks for words it knows, so it won't understand everything. When it doesn't, it says so
instead of guessing. It also won't say *why* something happened, because a chart can't tell
you that.

I tested it on 1,000 practice questions made with Adaption, written the way students
type. See [questions/README.md](questions/README.md) for how it did.

## Privacy

- A chart's picture is only sent to the backend when you choose to listen to it. The
  backend sends it to Google's Gemini to be read. Pictures are never saved to disk.
- To find charts, the extension may download some of a page's images a second time, to look
  at their colors. That happens inside your browser, and nothing is sent to the backend.
- If you **speak** a question, Chrome sends the recording to its speech service to turn it
  into text. Typed questions only go to the backend.

## Limits

- Values are read from a picture, so they're estimates unless they're printed on the chart.
- It can miss charts that are JPEGs from another website with no description. Right-click
  the picture and choose **Listen to this chart** instead.
- If it has to take a screenshot, it only gets the part of the chart that's on screen.
- A free Gemini key only allows a few charts a day (20 on the main model when I tested it).
  Two backup models take over after that, and the last one always comes with a spoken
  warning, because it misread a crowded chart in my tests.
- Three of the five charts on the practice page (the two pictures and the last one) use
  Gemini readings that were saved earlier, so trying them doesn't use up the limit. Every
  other chart is read live.
- Pie charts play as separate notes, one per slice. Maps and diagrams aren't supported.

## Put the backend online

`render.yaml` has everything [Render](https://render.com) needs for a free server:

1. In the Render dashboard choose **New > Blueprint** and pick this repo.
2. Paste your Gemini key when it asks for `GEMINI_API_KEY`.
3. When it's live, open the extension's popup, then **For developers**, and enter the
   server's address. The extension uses mine by default.

Free servers go to sleep after 15 minutes without visitors. The first chart after that
takes about a minute, and the extension keeps saying "Still reading" while it waits.

## For developers

```bash
pip install -r backend/requirements-dev.txt
pytest backend                            # run the tests
python backend/extract.py test_charts     # score Gemini on the sample charts
python questions/make_questions.py        # invent practice questions with Adaption
python questions/check_questions.py       # see how the question answering does on them
```

| Folder | What's in it |
| --- | --- |
| `backend/` | The server: `extract.py` reads charts, `describe.py` writes summaries, `qa.py` answers questions, `classify.py` runs the classifier |
| `extension/` | The extension: `find.js` finds charts, `sonify.js` makes the sound, `player.js` handles the keys |
| `training/` | Makes the training pictures and trains the classifier |
| `demo/`, `test_charts/` | A practice page and sample charts |

## How I made it

I came up with Chart Sonifier and built it on my own: I decided what it should do, how it
should sound, and how a blind student would use it with only a keyboard, then tested it on
real websites and fixed what didn't work.

I used a few tools along the way: Claude helped me write and debug code, Adaption made
the practice questions, and the app uses Google's Gemini to read values from chart images.

## License

MIT. See [LICENSE](LICENSE).

# Chart Sonifier

A Chrome extension that turns charts on webpages into sound and speech, so blind and
low-vision students can understand graphs on their own.

Built solo for LaunchHacks V (December 2026). **Work in progress.**

## How it works

1. The extension finds a chart on the page and sends the image to a small Python backend.
2. A small neural network we trained ourselves checks that it's a chart, and what kind.
   [How it was trained, and how well it does](training/README.md)
3. A vision model reads the values off the image. That is its only job.
4. Our own code works out the high, low, change and trend, and writes the summary.
5. The extension plays the data as rising and falling tones, then speaks the summary.

## Backend setup

Needs Python 3.12 or newer.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements-dev.txt
cp backend/.env.example backend/.env   # then add your Gemini key
```

Run the tests:

```bash
pytest backend
```

Start the server, then try it at http://localhost:8000/docs:

```bash
uvicorn app:app --app-dir backend --reload
```

Check how well it reads the sample charts. This uses your Gemini key:

```bash
python backend/extract.py test_charts
```

## Install the extension

1. Start the backend (above).
2. Open `chrome://extensions` in Chrome and turn on **Developer mode**.
3. Click **Load unpacked** and choose the `extension` folder.
4. Serve the demo page with `python -m http.server 8080`, then open
   http://localhost:8080/demo/

There are three ways to listen to a chart:

- Tab to its **Listen** button and press Enter
- Press **Alt+Shift+C** (Option+Shift+C on a Mac) for the focused or largest chart
- Right-click it and choose **Listen to this chart**

The chart player opens and says what the chart is, plays it, then reads a full summary. Higher notes are higher
values, and the sound moves from your left ear to your right ear, so use headphones.

| Key | What it does |
| --- | --- |
| Space | Play, pause or carry on |
| Left / Right | Previous or next point: hear its tone, then its value |
| Home / End | First or last point |
| Up / Down | Switch between lines or bar colors, or pick all of them |
| S | Repeat the summary |
| V | Switch between your screen reader's voice and the browser's voice |
| Escape | Stop and go back to where you were |

Lines play as one sliding sound and bars as separate notes. A bright tick marks the
highest point and a dull tick marks the lowest.

**No screen reader?** Press V once, or you won't hear any speech.

It finds charts that are images, canvases or inline SVGs. It can't yet see charts inside
iframes. A chart's picture is only sent to the backend when you choose to listen to it.

## Put the backend online

`render.yaml` has everything [Render](https://render.com) needs for a free server:

1. In the Render dashboard choose **New > Blueprint** and pick this repo.
2. Paste your Gemini key when it asks for `GEMINI_API_KEY`.
3. When it's live, open the extension's popup, then **For developers**, and enter the
   server's address.

Free servers go to sleep after 15 minutes without visitors. The first chart after that
takes about a minute, and the extension keeps saying "Still reading" while it waits.

## AI assistance

This project was built with help from Claude, an AI coding assistant, which wrote code
under my direction. The running app uses Google's Gemini to read values from chart images.

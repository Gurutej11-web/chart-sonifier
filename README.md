# Chart Sonifier

A Chrome extension that turns charts on webpages into sound and speech, so blind and
low-vision students can understand graphs on their own.

Built solo for LaunchHacks V (December 2026). **Work in progress.**

## How it will work

1. The extension finds a chart on the page and sends the image to a small Python backend.
2. A vision model reads the values off the image. That is the AI's only job.
3. Our own code works out the high, low, change and trend, and writes the summary.
4. The extension speaks the summary and plays the data as rising and falling tones.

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

It finds charts that are images, canvases or inline SVGs. It can't yet see charts inside
iframes. A chart's picture is only sent to the backend when you choose to listen to it.

## AI assistance

This project was built with help from Claude, an AI coding assistant, which wrote code
under my direction. The running app uses Google's Gemini to read values from chart images.

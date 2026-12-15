"""Asks Adaption to invent practice questions for the question answering in qa.py.

Each row is a small made-up chart, a question a student might ask about it, and the
right answer. check_questions.py then sees how qa.py does on them.

    python questions/make_questions.py         # only asks what it would cost
    python questions/make_questions.py --go    # makes the questions (uses credits)
    python questions/make_questions.py 300     # fewer rows, if 1,000 costs too much

Needs ADAPTION_API_KEY in backend/.env.
"""

import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE.parent / "backend" / ".env")

API = "https://api.prod.adaptionlabs.ai/api/v1"
OUTPUT = HERE / "questions.jsonl"
ROWS = 1000  # the default

DESCRIPTION = """\
Questions that high school students who are blind or have low vision ask about a chart
in their homework, with correct answers.

The prompt of every row is exactly two lines and nothing else:
CHART: {one chart as JSON on a single line}
QUESTION: {the question}

The chart JSON has exactly these fields:
{"chart_type": "bar" or "line" or "scatter" or "pie", "title": "...", "x_label": "...",
 "y_label": "...", "y_unit": "..." (for example "%", "$", "°F", "cm" or ""),
 "series": [{"name": "...", "points": [{"x": "Jan" or 2019 or 3.5, "y": 42}]}],
 "confidence": "high", "notes": ""}
y is always a plain number with no commas or symbols. Use 1 to 4 series with 3 to 15
points each. Series in one chart share the same x values. Topics come from school
subjects: science, history, economics, health, sports, weather, and school life.

Questions are short and casual, the way a teenager would type or say them, with
some typos and spoken phrasing. Mix: highest and lowest, a value at one place,
comparing two series, biggest rise or drop, trend, totals and averages, values above
or below a number, ranking, between two places, when two lines cross, and questions
the chart can't answer, like why something happened or what comes next.

The completion is one or two short sentences that answer from the chart data only, with
the numbers and units. If the chart can't answer it, the completion says so.
"""


def ask(client: httpx.Client, method: str, path: str, **options) -> httpx.Response:
    response = client.request(method, API + path, **options)
    if response.status_code >= 400:
        sys.exit(f"Adaption said {response.status_code}: {response.text[:500]}")
    return response


def main() -> None:
    key = os.getenv("ADAPTION_API_KEY", "").strip()
    if not key:
        sys.exit("Put your key after ADAPTION_API_KEY= in backend/.env first.")
    go = "--go" in sys.argv
    rows = next((int(a) for a in sys.argv[1:] if a.isdigit()), ROWS)
    request = {
        "name": "Chart Sonifier student questions",
        "dataset_prompt": DESCRIPTION,
        "rows": rows,
        "training_type": "instruction_dataset",
        "estimate": not go,
        "idempotency_key": f"chart-sonifier-questions-{rows}",  # a second --go can't pay twice
    }
    headers = {"Authorization": f"Bearer {key}"}
    with httpx.Client(headers=headers, timeout=60) as client:
        reply = ask(client, "POST", "/datasets/invent", json=request).json()
        credits = reply.get("estimated_credits")
        print(f"{rows} rows cost about {credits} credits. You have {reply.get('available_credits')}.")
        if not go:
            print("Nothing was made. Run it again with --go to make them.")
            return

        dataset = reply["id"]
        print(f"Making dataset {dataset}. This can take a few minutes.")
        while True:
            status = ask(client, "GET", f"/datasets/{dataset}/status").json()
            done = (status.get("progress") or {}).get("percent")
            print(f"  {status['status']} {done if done is not None else ''}")
            if status["status"] == "succeeded":
                break
            if status["status"] == "failed":
                sys.exit(f"It failed: {status.get('error_data')}")
            time.sleep(10)

        file = ask(client, "GET", f"/datasets/{dataset}/download", params={"fileFormat": "jsonl"})
        OUTPUT.write_bytes(file.content)
        print(f"Saved {status.get('row_count')} rows to {OUTPUT}")


if __name__ == "__main__":
    main()

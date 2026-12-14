"""Gemini's readings of the sample charts, saved so the demo page always works.

Free Gemini keys only allow a few charts a day, and the demo page shouldn't use them up.
These are real readings, not typed in by hand. To make them again:

    python backend/saved.py
"""

import asyncio
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import Image

from extract import extract_chart
from schema import ChartData

SAVED_FILE = Path(__file__).parent / "saved_readings.json"
CHARTS = Path(__file__).parents[1] / "test_charts"


def picture_key(image: bytes) -> str:
    """The same picture always gets the same key, even if the file was saved again."""
    with Image.open(io.BytesIO(image)) as picture:
        pixels = picture.convert("RGB")
        return hashlib.sha256(f"{pixels.size}".encode() + pixels.tobytes()).hexdigest()


@lru_cache
def saved_readings() -> dict:
    if not SAVED_FILE.exists():
        return {}
    return json.loads(SAVED_FILE.read_text("utf-8"))


def find_saved(image: bytes) -> Optional[ChartData]:
    try:
        with Image.open(io.BytesIO(image)) as picture:
            if list(picture.size) not in [r["size"] for r in saved_readings().values()]:
                return None  # skips reading all the pixels of most pictures
        reading = saved_readings().get(picture_key(image))
    except (OSError, ValueError, Image.DecompressionBombError):
        return None  # not a picture we can open; the normal checks deal with it
    return ChartData.model_validate(reading["chart"]) if reading else None


async def save_all():
    readings = {}
    for path in sorted(CHARTS.glob("*.png")):
        image = path.read_bytes()
        chart = await extract_chart(image)
        with Image.open(path) as picture:
            size = list(picture.size)
        readings[picture_key(image)] = {
            "file": path.name,
            "size": size,
            "chart": chart.model_dump(),
        }
        print(f"Saved {path.name}")
    text = json.dumps(readings, indent=1, ensure_ascii=False)
    SAVED_FILE.write_text(text + "\n", "utf-8")


if __name__ == "__main__":
    asyncio.run(save_all())

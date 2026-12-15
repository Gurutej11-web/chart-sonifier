"""The web server the extension talks to.

Run it from the repo root:  uvicorn app:app --app-dir backend --reload
Then try it at http://localhost:8000/docs
"""

import asyncio
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from classify import SURE, SURE_NOT_A_CHART, classify
from describe import (
    SeriesStats,
    chart_stats,
    introduce,
    sort_points,
    spoken_points,
    summarize,
)
from extract import (
    MAX_IMAGE_BYTES,
    BadImage,
    ExtractError,
    ImageTooBig,
    NotAChart,
    NotConfigured,
    ServiceBusy,
    extract_chart,
)
from fetch import BadAddress, DownloadFailed, decode_data_url, download_image
from limits import Cache, DailyLimit, TooManyRequests, image_key, rate_limit_from_env
from qa import answer_question
from saved import find_saved
from schema import ChartData

app = FastAPI(title="Chart Sonifier")
cache = Cache()
rate_limit = rate_limit_from_env()
in_progress: dict[str, asyncio.Task] = {}  # images being read right now

# A 10 MB image grows by a third as base64, plus a little room for the rest.
MAX_BODY_BYTES = MAX_IMAGE_BYTES * 4 // 3 + 10_000

ERROR_STATUS = {
    BadAddress: 400,
    BadImage: 415,
    DownloadFailed: 502,
    ImageTooBig: 413,
    NotAChart: 422,
    NotConfigured: 503,
    ServiceBusy: 503,
    TooManyRequests: 429,
    DailyLimit: 429,
}


class ImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: Optional[str] = None
    data_url: Optional[str] = None

    @model_validator(mode="after")
    def exactly_one(self):
        if bool(self.url) == bool(self.data_url):
            raise ValueError("send either url or data_url")
        return self


class ChartResponse(BaseModel):
    chart: ChartData
    stats: list[SeriesStats]
    intro: str  # the first part of the summary, said before the tones
    summary: str
    short_summary: str
    spoken_points: list[list[str]]  # one list per series, same order as the points


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chart: ChartData
    question: str = Field(min_length=1, max_length=300)
    series: Optional[int] = Field(default=None, ge=0)  # the one the student is on


# Every error has the same shape, {"error": "..."}, with a message the extension
# can read aloud as it is.
@app.exception_handler(ExtractError)
async def extract_error(request: Request, error: ExtractError):
    status = ERROR_STATUS.get(type(error), 502)
    return JSONResponse({"error": str(error)}, status_code=status)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, error: RequestValidationError):
    return JSONResponse({"error": "That request wasn't valid."}, status_code=400)


@app.middleware("http")
async def refuse_huge_requests(request: Request, call_next):
    """Turn away oversized uploads before reading them into memory."""
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"error": "That request wasn't valid."}, status_code=411)
        if int(length) > MAX_BODY_BYTES:
            return JSONResponse({"error": ImageTooBig.message}, status_code=413)
    return await call_next(request)


async def read_and_remember(image: bytes, key: str, hint: Optional[str]) -> ChartData:
    try:
        chart = sort_points(await extract_chart(image, hint=hint))
    except NotAChart:
        cache.put(key, NotAChart)
        raise
    # Shaky readings aren't kept, so trying again can do better.
    if chart.confidence != "low":
        cache.put(key, chart)
    return chart


async def find_chart(image: bytes, request: Request) -> ChartData:
    key = image_key(image)
    known = cache.get(key)
    if known is NotAChart:
        raise NotAChart()
    if known:
        return known
    saved = await asyncio.to_thread(find_saved, image)
    if saved:
        return saved

    # Our own classifier looks first. It's free, so it can save a Gemini call.
    guess = await asyncio.to_thread(classify, image)
    hint = None
    if guess and guess.label == "not_a_chart":
        if guess.sureness >= SURE_NOT_A_CHART:
            cache.put(key, NotAChart)
            raise NotAChart()
    elif guess and guess.sureness >= SURE:
        hint = guess.label

    if key not in in_progress:
        rate_limit.check(request.client.host if request.client else "unknown")
        task = asyncio.create_task(read_and_remember(image, key, hint))
        in_progress[key] = task
        task.add_done_callback(lambda _: in_progress.pop(key, None))
    # shield: if this visitor gives up waiting, the reading still finishes, and
    # their next try gets the answer without paying for it again.
    return await asyncio.shield(in_progress[key])


async def read_chart(image: bytes, request: Request) -> ChartResponse:
    chart = await find_chart(image, request)
    stats = chart_stats(chart)
    return ChartResponse(
        chart=chart,
        stats=stats,
        intro=introduce(chart),
        summary=summarize(chart, stats),
        short_summary=summarize(chart, stats, short=True),
        spoken_points=spoken_points(chart),
    )


# The practice page, so anyone can try the extension without setting anything up.
ROOT = Path(__file__).parents[1]
app.mount("/demo", StaticFiles(directory=ROOT / "demo", html=True), name="demo")
app.mount("/test_charts", StaticFiles(directory=ROOT / "test_charts"), name="charts")


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse("/demo/")


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/extract")
async def extract(body: ImageRequest, request: Request) -> ChartResponse:
    """Read a chart from its web address, or from the image itself as a data URL."""
    if body.data_url:
        return await read_chart(decode_data_url(body.data_url), request)
    return await read_chart(await download_image(body.url), request)


@app.post("/extract-file")
async def extract_file(file: UploadFile, request: Request) -> ChartResponse:
    """Upload an image. Used for testing and the demo page."""
    # One byte past the limit is enough to know it's too big.
    return await read_chart(await file.read(MAX_IMAGE_BYTES + 1), request)


# Not "async", so a long calculation can't hold up everyone else's requests.
@app.post("/ask")
def ask(body: Question) -> dict[str, str]:
    """Answer a question about a chart that was already read. Doesn't use AI."""
    selected = body.series if (body.series or 0) < len(body.chart.series) else None
    return {"answer": answer_question(body.chart, body.question, selected)}

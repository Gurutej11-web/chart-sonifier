"""The web server the extension talks to.

Run it from the repo root:  uvicorn app:app --app-dir backend --reload
Then try it at http://localhost:8000/docs
"""

from typing import Optional

from fastapi import FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, model_validator

from describe import SeriesStats, chart_stats, sort_points, spoken_points, summarize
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
from schema import ChartData

app = FastAPI(title="Chart Sonifier")
cache = Cache()
rate_limit = rate_limit_from_env()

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
    summary: str
    spoken_points: list[list[str]]  # one list per series, same order as the points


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


async def read_chart(image: bytes, request: Request) -> ChartResponse:
    key = image_key(image)
    chart = cache.get(key)
    if chart is NotAChart:
        raise NotAChart()
    if chart is None:
        rate_limit.check(request.client.host if request.client else "unknown")
        try:
            chart = sort_points(await extract_chart(image))
        except NotAChart:
            cache.put(key, NotAChart)
            raise
        # Shaky readings aren't kept, so trying again can do better.
        if chart.confidence != "low":
            cache.put(key, chart)
    stats = chart_stats(chart)
    return ChartResponse(
        chart=chart,
        stats=stats,
        summary=summarize(chart, stats),
        spoken_points=spoken_points(chart),
    )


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

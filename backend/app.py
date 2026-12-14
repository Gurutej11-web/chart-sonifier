"""The web server the extension talks to.

Run it from the repo root:  uvicorn app:app --app-dir backend --reload
Then try it at http://localhost:8000/docs
"""

from typing import Optional

from fastapi import FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, model_validator

from describe import SeriesStats, chart_stats, summarize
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
from schema import ChartData

app = FastAPI(title="Chart Sonifier")

ERROR_STATUS = {
    BadAddress: 400,
    BadImage: 415,
    DownloadFailed: 502,
    ImageTooBig: 413,
    NotAChart: 422,
    NotConfigured: 503,
    ServiceBusy: 503,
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


# Every error has the same shape, {"error": "..."}, with a message the extension
# can read aloud as it is.
@app.exception_handler(ExtractError)
async def extract_error(request: Request, error: ExtractError):
    status = ERROR_STATUS.get(type(error), 502)
    return JSONResponse({"error": str(error)}, status_code=status)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, error: RequestValidationError):
    return JSONResponse({"error": "That request wasn't valid."}, status_code=400)


async def read_chart(image: bytes) -> ChartResponse:
    chart = await extract_chart(image)
    stats = chart_stats(chart)
    return ChartResponse(chart=chart, stats=stats, summary=summarize(chart, stats))


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/extract")
async def extract(request: ImageRequest) -> ChartResponse:
    """Read a chart from its web address, or from the image itself as a data URL."""
    if request.data_url:
        return await read_chart(decode_data_url(request.data_url))
    return await read_chart(await download_image(request.url))


@app.post("/extract-file")
async def extract_file(file: UploadFile) -> ChartResponse:
    """Upload an image. Used for testing and the demo page."""
    # One byte past the limit is enough to know it's too big.
    return await read_chart(await file.read(MAX_IMAGE_BYTES + 1))

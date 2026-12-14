"""Tests extraction with a pretend Gemini, so they're free and need no key."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

import extract
from extract import (
    BadImage,
    DailyLimit,
    ExtractError,
    ImageTooBig,
    NotAChart,
    NotConfigured,
    ServiceBusy,
    extract_chart,
)

CHARTS = Path(__file__).parents[2] / "test_charts"
PNG = (CHARTS / "line_temperature.png").read_bytes()
ANSWER = json.loads((CHARTS / "line_temperature.json").read_text(encoding="utf-8"))
GOOD = {"is_chart": True, "chart": ANSWER}


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_BACKUP_MODELS", "")


def gemini_says(reply):
    text = reply if isinstance(reply, str) else json.dumps(reply)
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}
    )


def run(*responses, image=PNG):
    """Extract a chart while Gemini gives these responses in turn."""
    waiting = list(responses)
    requests = []

    def handle(request):
        requests.append(request)
        response = waiting.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    async def go():
        transport = httpx.MockTransport(handle)
        async with httpx.AsyncClient(transport=transport) as client:
            return await extract_chart(image, client)

    try:
        return asyncio.run(go()), requests
    except ExtractError as error:
        error.requests = requests
        raise


def test_good_answer_becomes_chart_data():
    chart, requests = run(gemini_says(GOOD))
    assert chart.title == "Monthly temperature in Austin"
    assert len(chart.series[0].points) == 12
    assert len(requests) == 1


def test_request_has_the_image_key_and_schema():
    _, [request] = run(gemini_says(GOOD))
    body = json.loads(request.content)
    image_part = body["contents"][0]["parts"][0]["inlineData"]
    assert image_part["mimeType"] == "image/png"
    assert request.headers["x-goog-api-key"] == "test-key"
    assert "test-key" not in str(request.url)
    assert "is_chart" in json.dumps(body["generationConfig"]["responseJsonSchema"])


def test_bad_answer_is_retried_with_the_reason():
    bad = json.loads(json.dumps(GOOD))
    bad["chart"]["series"][0]["points"][0]["y"] = "sixty two"
    chart, requests = run(gemini_says(bad), gemini_says(GOOD))
    assert chart.series[0].points[0].y == 62
    retry_prompt = json.loads(requests[1].content)["contents"][0]["parts"][1]["text"]
    assert "rejected" in retry_prompt
    assert "points.0.y" in retry_prompt


def test_gives_up_after_two_bad_answers():
    with pytest.raises(ExtractError) as caught:
        run(gemini_says("not json"), gemini_says("{}"))
    assert str(caught.value) == "Couldn't read this chart."
    assert len(caught.value.requests) == 2


def test_blocked_answer_is_retried():
    chart, requests = run(httpx.Response(200, json={"candidates": []}), gemini_says(GOOD))
    assert chart and len(requests) == 2


def test_not_a_chart():
    with pytest.raises(NotAChart) as caught:
        run(gemini_says({"is_chart": False, "chart": None}))
    assert len(caught.value.requests) == 1


@pytest.mark.parametrize(
    "response, error",
    [
        (httpx.Response(429), ServiceBusy),
        (httpx.Response(429, text="Requests per day limit exceeded"), DailyLimit),
        (httpx.Response(503), ServiceBusy),
        (httpx.ConnectError("offline"), ServiceBusy),
        (httpx.Response(403), NotConfigured),
        (httpx.Response(400, text='{"reason": "API_KEY_INVALID"}'), NotConfigured),
        (httpx.Response(404), ExtractError),
    ],
)
def test_service_problems(response, error):
    with pytest.raises(error):
        run(response)


def test_missing_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(NotConfigured):
        run()


def test_bad_images_never_reach_gemini(monkeypatch):
    with pytest.raises(BadImage):
        run(image=b"<svg></svg>")
    monkeypatch.setattr(extract, "MAX_IMAGE_BYTES", 10)
    with pytest.raises(ImageTooBig):
        run()


def test_hint_is_added_to_the_prompt():
    def prompt(hint):
        return extract.build_request(PNG, hint=hint)["contents"][0]["parts"][1]["text"]

    assert "thinks this is a line chart" in prompt("line")
    assert "classifier" not in prompt(None)


def test_command_line_waits_when_gemini_is_busy(monkeypatch):
    calls = []

    async def busy_once(image, client, hint):
        calls.append(hint)
        if len(calls) == 1:
            raise extract.ServiceBusy()
        return "chart"

    monkeypatch.setattr(extract, "extract_chart", busy_once)
    monkeypatch.setattr(extract, "BUSY_WAITS", [0, 0])
    picture = Path(__file__).parents[2] / "test_charts" / "bar_fundraiser.png"
    assert asyncio.run(extract._read_one(picture.read_bytes(), None)) == "chart"
    assert len(calls) == 2


def test_gemini_gets_a_format_without_size_limits():
    config = extract.build_request(PNG)["generationConfig"]
    sent = json.dumps(config["responseJsonSchema"])
    assert "series" in sent and "chart_type" in sent
    assert not any(limit in sent for limit in extract.SIZE_LIMITS)


def test_backup_model_takes_over(monkeypatch):
    monkeypatch.setenv("GEMINI_BACKUP_MODELS", "second, third")
    used_up = httpx.Response(429, text="Requests per day limit exceeded")
    chart, requests = run(used_up, httpx.Response(503), gemini_says(GOOD))
    assert chart.title == ANSWER["title"]
    assert ["test-model" in str(r.url) for r in requests] == [True, False, False]
    assert "third" in str(requests[2].url)


def test_all_models_used_up_or_busy(monkeypatch):
    monkeypatch.setenv("GEMINI_BACKUP_MODELS", "second")
    used_up = httpx.Response(429, text="Requests per day limit exceeded")
    with pytest.raises(DailyLimit):
        run(used_up, used_up)
    with pytest.raises(ServiceBusy):
        run(used_up, httpx.Response(503))


def test_less_careful_model_never_sounds_sure(monkeypatch):
    monkeypatch.setenv("GEMINI_BACKUP_MODELS", "gemini-3.5-flash-lite")
    assert ANSWER["confidence"] == "high"
    chart, _ = run(httpx.Response(503), gemini_says(GOOD))
    assert chart.confidence == "low"

import asyncio
import base64
import io
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as server
from classify import Guess
from extract import ExtractError, NotAChart, ServiceBusy
from limits import Cache, RateLimit
from saved import find_saved
from schema import ChartData

CHARTS = Path(__file__).parents[2] / "test_charts"
PNG = (CHARTS / "bar_fundraiser.png").read_bytes()
CHART = ChartData.model_validate_json((CHARTS / "bar_fundraiser.json").read_text("utf-8"))

client = TestClient(server.app)


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(server, "cache", Cache())
    monkeypatch.setattr(server, "find_saved", lambda image: None)
    monkeypatch.setattr(server, "rate_limit", RateLimit(per_minute=5, per_day=100))


def upload(image=PNG):
    return client.post("/extract-file", files={"file": ("chart.png", image)})


@pytest.fixture
def gemini(monkeypatch):
    """Choose what extraction does: return a chart, or raise an error."""

    calls = []

    def use(result):
        async def fake(image, hint=None):
            calls.append(image)
            use.hints.append(hint)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(server, "extract_chart", fake)

    use.calls = calls
    use.hints = []
    return use


def test_health():
    assert client.get("/health").json() == {"ok": True}


def test_upload_returns_chart_stats_and_summary(gemini):
    gemini(CHART)
    response = upload()
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "chart",
        "stats",
        "intro",
        "summary",
        "short_summary",
        "spoken_points",
    }
    assert body["chart"]["title"] == "School fundraiser by grade"
    assert body["stats"][0]["max"] == {"x": "Grade 12", "y": 2400, "also_at": []}
    assert body["stats"][0]["change_pct"] == 100.0
    assert "2,400 dollars" in body["summary"]
    assert body["intro"].startswith("Bar chart titled School fundraiser by grade")
    assert "2,400" not in body["intro"]
    assert "2,400 dollars" in body["short_summary"]
    assert "It starts" in body["summary"] and "It starts" not in body["short_summary"]
    assert body["spoken_points"][0][0] == "Grade 9: 1,200 dollars"


def test_scatter_points_come_back_left_to_right(gemini):
    points = [{"x": 3, "y": 9}, {"x": 1, "y": 5}]
    gemini(
        ChartData.model_validate(
            {"chart_type": "scatter", "confidence": "high", "series": [{"points": points}]}
        )
    )
    body = upload().json()
    assert [p["x"] for p in body["chart"]["series"][0]["points"]] == [1, 3]
    assert body["spoken_points"] == [["1: 5", "3: 9"]]


@pytest.mark.parametrize(
    "error, status", [(NotAChart(), 422), (ServiceBusy(), 503), (ExtractError(), 502)]
)
def test_errors_are_speakable(gemini, error, status):
    gemini(error)
    response = upload()
    assert response.status_code == status
    assert response.json() == {"error": str(error)}


def test_real_checks_run_on_bad_files():
    assert upload(b"hello").status_code == 415
    assert upload(b"x" * (10 * 1024 * 1024 + 1)).status_code == 413


def test_missing_file_gets_a_clear_error():
    response = client.post("/extract-file")
    assert response.status_code == 400
    assert "error" in response.json()


def test_extract_takes_a_data_url(gemini):
    gemini(CHART)
    data_url = "data:image/png;base64," + base64.b64encode(PNG).decode()
    response = client.post("/extract", json={"data_url": data_url})
    assert response.status_code == 200
    assert response.json()["chart"]["title"] == CHART.title


def test_extract_downloads_a_url(gemini, monkeypatch):
    gemini(CHART)

    async def fake_download(url):
        assert url == "https://charts.example/a.png"
        return PNG

    monkeypatch.setattr(server, "download_image", fake_download)
    response = client.post("/extract", json={"url": "https://charts.example/a.png"})
    assert response.status_code == 200


def test_extract_refuses_private_addresses():
    response = client.post("/extract", json={"url": "http://127.0.0.1/secret"})
    assert response.status_code == 400
    assert response.json() == {"error": "That image address can't be used."}


@pytest.mark.parametrize("body", [{}, {"url": "https://a.b", "data_url": "data:"}, {"x": 1}])
def test_extract_needs_exactly_one_source(body):
    assert client.post("/extract", json=body).status_code == 400


def test_same_image_is_only_read_once(gemini):
    gemini(CHART)
    assert upload().json() == upload().json()
    assert len(gemini.calls) == 1


def test_not_a_chart_is_remembered_but_failures_are_not(gemini):
    gemini(NotAChart())
    assert upload().status_code == upload().status_code == 422
    assert len(gemini.calls) == 1
    gemini(ServiceBusy())
    upload(b"other"), upload(b"other")
    assert len(gemini.calls) == 3


def test_low_confidence_is_not_cached(gemini):
    gemini(CHART.model_copy(update={"confidence": "low"}))
    upload(), upload()
    assert len(gemini.calls) == 2


def test_rate_limit_is_speakable_and_cached_charts_still_work(gemini):
    gemini(CHART)
    for i in range(5):
        assert upload(b"chart %d" % i).status_code == 200
    blocked = upload(b"one more")
    assert blocked.status_code == 429
    assert "Wait a minute" in blocked.json()["error"]
    assert upload(b"chart 0").status_code == 200


def test_huge_requests_are_refused_early():
    assert client.post("/extract", content=b"x" * 14_000_000).status_code == 413


def test_two_requests_at_once_share_one_reading(monkeypatch):
    calls = []

    async def slow(image, hint=None):
        calls.append(image)
        await asyncio.sleep(0.05)
        return CHART

    monkeypatch.setattr(server, "extract_chart", slow)

    async def go():
        transport = httpx.ASGITransport(app=server.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as web:
            send = lambda: web.post("/extract-file", files={"file": ("a.png", PNG)})
            # The first visitor gives up early. The second still gets the answer.
            impatient = asyncio.create_task(send())
            await asyncio.sleep(0.02)
            impatient.cancel()
            return await send()

    assert asyncio.run(go()).status_code == 200
    assert len(calls) == 1
    assert server.in_progress == {}


def test_summary_starts_with_the_intro_even_with_a_warning(gemini):
    # The extension cuts the intro off the front, so it isn't said twice.
    gemini(CHART.model_copy(update={"confidence": "low"}))
    body = upload().json()
    assert body["intro"].startswith("This chart was hard to read")
    assert body["summary"].startswith(body["intro"] + " ")
    assert body["short_summary"].startswith(body["intro"] + " ")


def test_classifier_passes_on_the_chart_type(gemini):
    gemini(CHART)
    upload()
    assert gemini.hints == ["bar"]


@pytest.mark.parametrize("sureness, status, calls", [(0.98, 422, 0), (0.95, 200, 1)])
def test_only_a_sure_classifier_can_turn_a_picture_away(
    gemini, monkeypatch, sureness, status, calls
):
    gemini(CHART)
    guess = Guess(label="not_a_chart", sureness=sureness)
    monkeypatch.setattr(server, "classify", lambda image: guess)
    assert upload().status_code == status
    assert len(gemini.calls) == calls
    if calls:
        assert gemini.hints == [None]


def ask(**body):
    return client.post("/ask", json={"chart": CHART.model_dump(), **body})


def test_ask():
    reply = ask(question="Who raised the most?")
    assert reply.json() == {"answer": "The highest value is 2,400 dollars in Grade 12."}
    assert ask(question="Who raised the most?", series=99).json() == reply.json()


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "a" * 301}, {"question": "hi", "series": -1}])
def test_ask_refuses_bad_requests(body):
    assert ask(**body).status_code == 400


def test_sample_charts_use_saved_readings(gemini, monkeypatch):
    monkeypatch.setattr(server, "find_saved", find_saved)
    gemini(ServiceBusy())
    # Saved again as another file, the way the browser sends it. Same pixels.
    copy = io.BytesIO()
    Image.open(io.BytesIO(PNG)).convert("RGBA").save(copy, "PNG", compress_level=1)
    assert copy.getvalue() != PNG
    response = upload(copy.getvalue())
    assert response.json()["chart"]["title"] == CHART.title
    assert gemini.calls == []


def test_demo_page_is_served():
    assert client.get("/", follow_redirects=False).headers["location"] == "/demo/"
    page = client.get("/demo/")
    assert page.status_code == 200 and "practice worksheet" in page.text
    assert client.get("/test_charts/bar_fundraiser.png").content == PNG
    assert client.get("/test_charts/../backend/.env").status_code == 404

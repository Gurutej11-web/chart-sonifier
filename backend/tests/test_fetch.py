import asyncio
import base64

import httpx
import pytest

import fetch
from extract import BadImage, ImageTooBig
from fetch import BadAddress, DownloadFailed, decode_data_url, download_image, is_public

NAMES = {
    "charts.example": ["93.184.216.34"],
    "cdn.example": ["93.184.216.35"],
    "sneaky.example": ["10.0.0.5"],
    "half-sneaky.example": ["93.184.216.34", "127.0.0.1"],
}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    async def look_up(host, port):
        if host in NAMES:
            return NAMES[host]
        try:
            is_public(host)
        except ValueError:
            raise OSError("no such host")
        return [host]

    monkeypatch.setattr(fetch, "look_up", look_up)


def download(url, handle):
    async def go():
        transport = httpx.MockTransport(handle)
        async with httpx.AsyncClient(transport=transport) as client:
            return await download_image(url, client)

    return asyncio.run(go())


def never(request):
    raise AssertionError("should not have connected")


def test_connects_to_the_checked_ip_with_the_real_name():
    def handle(request):
        assert request.url.host == "93.184.216.34"
        assert request.headers["host"] == "charts.example"
        assert request.extensions["sni_hostname"] == "charts.example"
        assert request.url.path == "/a.png"
        return httpx.Response(200, content=b"image")

    assert download("https://charts.example/a.png", handle) == b"image"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/a.png",
        "http://169.254.169.254/latest/meta-data",
        "http://192.168.1.1/",
        "http://[::1]/",
        "http://[::ffff:10.0.0.1]/",
        "http://sneaky.example/a.png",
        "http://half-sneaky.example/a.png",
        "http://charts.example:22/",
        "http://user:pw@charts.example/",
        "file:///etc/passwd",
        "ftp://charts.example/a.png",
        "not a url",
    ],
)
def test_private_and_odd_addresses_are_refused(url):
    with pytest.raises(BadAddress):
        download(url, never)


def test_redirects_are_followed_and_checked():
    def handle(request):
        if request.url.path == "/a.png":
            return httpx.Response(302, headers={"location": "https://cdn.example/b.png"})
        assert request.headers["host"] == "cdn.example"
        return httpx.Response(200, content=b"moved")

    assert download("https://charts.example/a.png", handle) == b"moved"

    def to_private(request):
        return httpx.Response(302, headers={"location": "http://sneaky.example/"})

    with pytest.raises(BadAddress):
        download("https://charts.example/a.png", to_private)

    def forever(request):
        return httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(DownloadFailed):
        download("https://charts.example/a.png", forever)


def test_failures_and_size_limit(monkeypatch):
    with pytest.raises(DownloadFailed):
        download("https://charts.example/a.png", lambda r: httpx.Response(404))
    with pytest.raises(DownloadFailed):
        download("https://nowhere.example/a.png", never)
    monkeypatch.setattr(fetch, "MAX_IMAGE_BYTES", 4)
    with pytest.raises(ImageTooBig):
        download("https://charts.example/a.png", lambda r: httpx.Response(200, content=b"12345"))


def test_data_urls():
    good = "data:image/png;base64," + base64.b64encode(b"hi").decode()
    assert decode_data_url(good) == b"hi"
    for bad in ["", "data:text/html;base64,aGk=", "data:image/png,hi", "data:image/png;base64,!!"]:
        with pytest.raises(BadImage):
            decode_data_url(bad)

"""Gets image bytes from a web address or a data: URL.

The server downloads addresses that strangers send it, so it must never be
tricked into opening something private, like a machine on its own network.
"""

import asyncio
import base64
import binascii
import ipaddress
import socket
from typing import Optional

import httpx

from extract import MAX_IMAGE_BYTES, BadImage, ExtractError, ImageTooBig

MAX_REDIRECTS = 4
TIMEOUT_SECONDS = 15


class DownloadFailed(ExtractError):
    message = "Couldn't download this chart's image."


class BadAddress(ExtractError):
    message = "That image address can't be used."


def decode_data_url(data_url: str) -> bytes:
    header, comma, data = data_url.partition(",")
    if not comma or not header.startswith("data:image/") or not header.endswith(";base64"):
        raise BadImage()
    if len(data) > MAX_IMAGE_BYTES * 4 / 3 + 4:  # base64 is a third bigger
        raise ImageTooBig()
    try:
        return base64.b64decode(data, validate=True)
    except binascii.Error as error:
        raise BadImage() from error


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    # An IPv4 address can hide inside an IPv6 one, so check the inner one.
    inner = getattr(ip, "ipv4_mapped", None) or getattr(ip, "sixtofour", None)
    if inner:
        ip = inner
    return ip.is_global and not ip.is_multicast


async def look_up(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [entry[4][0] for entry in found]


async def safe_address(url: httpx.URL) -> str:
    """The IP to connect to, after checking it isn't private."""
    if url.scheme not in ("http", "https") or not url.host or url.userinfo:
        raise BadAddress()
    port = url.port or (443 if url.scheme == "https" else 80)
    if port not in (80, 443):
        raise BadAddress()
    try:
        addresses = await look_up(url.host, port)
    except (OSError, UnicodeError) as error:
        raise DownloadFailed() from error
    if not addresses or not all(is_public(a) for a in addresses):
        raise BadAddress()
    return addresses[0]


async def download_image(address: str, client: Optional[httpx.AsyncClient] = None) -> bytes:
    if client is None:
        # trust_env=False: ignore proxy settings, so the checked IP is what's used.
        async with httpx.AsyncClient(trust_env=False) as new_client:
            return await download_image(address, new_client)

    try:
        url = httpx.URL(address)
    except httpx.InvalidURL as error:
        raise BadAddress() from error

    try:
        # Follow redirects by hand, because each new address needs checking too.
        for _ in range(MAX_REDIRECTS + 1):
            ip = await safe_address(url)
            # Connect to the exact IP that was checked. Looking the name up again
            # would let an attacker switch it to a private address in between.
            async with client.stream(
                "GET",
                url.copy_with(host=ip),
                headers={
                    "Host": url.netloc.decode("ascii"),
                    "Accept": "image/png,image/jpeg,image/webp",
                    "User-Agent": "ChartSonifier/1.0",
                },
                extensions={"sni_hostname": url.raw_host.decode("ascii")},
                follow_redirects=False,
                timeout=TIMEOUT_SECONDS,
            ) as response:
                if response.is_redirect:
                    url = url.join(response.headers["location"])
                    continue
                if response.status_code != 200:
                    raise DownloadFailed()
                image = bytearray()
                async for chunk in response.aiter_bytes():
                    image += chunk
                    if len(image) > MAX_IMAGE_BYTES:
                        raise ImageTooBig()
                return bytes(image)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise DownloadFailed() from error
    raise DownloadFailed()  # too many redirects

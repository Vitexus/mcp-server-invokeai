import asyncio
import hashlib
import importlib
import io
import sys
from pathlib import Path

import httpx
import pytest
from fastmcp import Client
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PUBLIC = "93.184.215.14"


def picture(image_format="JPEG", size=(32, 32)):
    output = io.BytesIO()
    Image.effect_noise(size, 80).convert("RGB").save(output, image_format)
    return output.getvalue()


@pytest.fixture
def from_url(monkeypatch):
    """Call upload_image with image_url; `web` answers the download, `dns` resolves host names."""
    monkeypatch.delenv("INVOKEAI_READ_ONLY", raising=False)
    monkeypatch.delenv("INVOKEAI_URL_UPLOAD", raising=False)
    mod = importlib.reload(importlib.import_module("mcp_server_invokeai.server"))
    state = {"web": lambda request: httpx.Response(200, content=picture()), "dns": {"img.example": [PUBLIC]}}
    downloads, uploads = [], []

    async def resolve(host, port):
        if host not in state["dns"]:
            raise mod._UrlRefused(f"image_url: the host {host!r} cannot be resolved.")
        return state["dns"][host]

    def web(request):
        downloads.append(request)
        return state["web"](request)

    def invokeai(request):
        uploads.append(request)
        return httpx.Response(200, json={"image_name": "uploaded.jpg"})

    monkeypatch.setattr(mod, "_resolve", resolve)
    monkeypatch.setattr(mod, "_url_client", lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(web), follow_redirects=False,
    ))

    def call(arguments):
        async def run():
            async with httpx.AsyncClient(
                base_url="http://invokeai.invalid", transport=httpx.MockTransport(invokeai),
            ) as http:
                monkeypatch.setattr(mod, "http_client", http)
                async with Client(mod.mcp) as client:
                    return await client.call_tool_mcp("upload_image", arguments)
        return asyncio.run(run())

    call.state, call.downloads, call.uploads, call.mod = state, downloads, uploads, mod
    return call


def text(result):
    return result.content[0].text


def test_downloads_from_a_public_address_and_uploads_the_exact_file(from_url):
    data = picture()
    from_url.state["web"] = lambda request: httpx.Response(200, content=data, headers={"content-type": "image/jpeg"})
    result = from_url({"image_url": "https://img.example/photo.jpg?x=1", "sha256": hashlib.sha256(data).hexdigest()})
    assert not result.is_error, result.content
    request, = from_url.downloads
    # connects to the checked address, with the original host name for HTTP and TLS
    assert request.url.host == PUBLIC and request.url.path == "/photo.jpg" and request.url.query == b"x=1"
    assert request.headers["host"] == "img.example"
    assert request.extensions["sni_hostname"] == "img.example"
    upload, = from_url.uploads
    assert upload.url.path == "/api/v1/images/upload" and data in upload.content
    assert "Image Name: uploaded.jpg" in text(result) and "Size: 32x32" in text(result)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/a.png", "http://10.11.182.105:9090/api/v1/images/i/x.png/full", "http://192.168.1.1/a.png",
    "http://169.254.169.254/latest/meta-data", "http://[::1]/a.png", "http://[::ffff:10.0.0.1]/a.png",
    "http://0.0.0.0/a.png", "http://100.64.0.1/a.png", "http://224.0.0.1/a.png",
])
def test_refuses_local_and_private_addresses(from_url, url):
    result = from_url({"image_url": url})
    assert result.is_error and "public internet address" in text(result)
    assert not from_url.downloads and not from_url.uploads


def test_refuses_a_public_name_that_resolves_into_the_local_network(from_url):
    from_url.state["dns"]["sneaky.example"] = [PUBLIC, "10.0.0.5"]
    result = from_url({"image_url": "https://sneaky.example/a.png"})
    assert result.is_error and "public internet address" in text(result)
    assert not from_url.downloads


@pytest.mark.parametrize("url, message", [
    ("file:///etc/passwd", "http:// or https://"), ("ftp://img.example/a.png", "http:// or https://"),
    ("https://user:secret@img.example/a.png", "user name or password"), ("not a url", "http:// or https://"),
    ("https://unknown.example/a.png", "cannot be resolved"),
])
def test_refuses_other_urls(from_url, url, message):
    result = from_url({"image_url": url})
    assert result.is_error and message in text(result)
    assert not from_url.downloads


def test_follows_redirects_but_checks_every_target(from_url):
    def web(request):
        if request.url.path == "/start":
            return httpx.Response(302, headers={"location": "https://img.example/final.jpg"})
        if request.url.path == "/final.jpg":
            return httpx.Response(200, content=picture())
        return httpx.Response(302, headers={"location": "http://127.0.0.1:9090/api/v1/images/upload"})

    from_url.state["web"] = web
    assert not from_url({"image_url": "https://img.example/start"}).is_error
    assert [r.url.path for r in from_url.downloads] == ["/start", "/final.jpg"]

    result = from_url({"image_url": "https://img.example/to-local"})
    assert result.is_error and "public internet address" in text(result)
    assert len(from_url.uploads) == 1


def test_redirect_loop_ends(from_url):
    from_url.state["web"] = lambda request: httpx.Response(302, headers={"location": "/again"})
    result = from_url({"image_url": "https://img.example/again"})
    assert result.is_error and "redirects more than" in text(result)
    assert len(from_url.downloads) == from_url.mod.MAX_URL_REDIRECTS + 1


@pytest.mark.parametrize("response, message", [
    (httpx.Response(404), "HTTP 404"),
    (httpx.Response(200, content=b"<html>not an image</html>"), "not a complete PNG, JPEG or WebP"),
    (httpx.Response(200, content=picture("GIF")), "not a complete PNG, JPEG or WebP"),
    (httpx.Response(200, content=picture()[:-200]), "not a complete PNG, JPEG or WebP"),
])
def test_refuses_failed_downloads_and_non_images(from_url, response, message):
    from_url.state["web"] = lambda request: response
    result = from_url({"image_url": "https://img.example/a"})
    assert result.is_error and message in text(result)
    assert not from_url.uploads


def test_size_limit_and_checksum(from_url, monkeypatch):
    monkeypatch.setattr(from_url.mod, "MAX_URL_UPLOAD_BYTES", 100)
    result = from_url({"image_url": "https://img.example/big.jpg"})
    assert result.is_error and "too large" in text(result)
    monkeypatch.setattr(from_url.mod, "MAX_URL_UPLOAD_BYTES", 20 * 1024 * 1024)
    result = from_url({"image_url": "https://img.example/a.jpg", "sha256": "0" * 64})
    assert result.is_error and "sha256" in text(result)
    assert not from_url.uploads


@pytest.mark.parametrize("arguments", [{}, {"image_url": "https://img.example/a.jpg", "data_base64": "AAAA"}])
def test_needs_exactly_one_source(from_url, arguments):
    result = from_url(arguments)
    assert result.is_error and "exactly one" in text(result)
    assert not from_url.downloads and not from_url.uploads


def test_can_be_switched_off(from_url, monkeypatch):
    monkeypatch.setattr(from_url.mod, "URL_UPLOAD", False)
    result = from_url({"image_url": "https://img.example/a.jpg"})
    assert result.is_error and "INVOKEAI_URL_UPLOAD" in text(result)
    assert not from_url.downloads

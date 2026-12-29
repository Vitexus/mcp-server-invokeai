"""The intermediate frame in a "still being generated" answer; InvokeAI is mocked."""

import asyncio
import base64
import importlib
import io
import os

import httpx
import pytest
from fastmcp import Client
from PIL import Image

from test_budget import _wire

KIB = 1024
NOTE = "unfinished intermediate frame"


def _picture(size=(104, 60), fmt="JPEG", noise=False):
    if noise:  # does not compress, so the answer reaches its size limit
        image = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    else:
        image = Image.new("RGB", size, "green")
    output = io.BytesIO()
    image.save(output, fmt)
    return output.getvalue()


def _url(data, kind="jpeg"):
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


def _record(item_id, data_url):
    image = None if data_url is None else {"width": 832, "height": 480, "dataURL": data_url}
    return {"item_id": item_id, "message": "Denoising", "percentage": 0.5, "image": image}


@pytest.fixture
def setup(monkeypatch):
    def make(records, response=None):
        monkeypatch.delenv("INVOKEAI_READ_ONLY", raising=False)
        if response is None:
            monkeypatch.delenv("INVOKEAI_MAX_RESPONSE_BYTES", raising=False)
        else:
            monkeypatch.setenv("INVOKEAI_MAX_RESPONSE_BYTES", str(response))
        mod = importlib.reload(importlib.import_module("mcp_server_invokeai.server"))
        requests = []

        def backend(request):
            path = request.url.path
            requests.append(path)
            if path.endswith("/status"):
                return httpx.Response(200, json={"total": 1, "completed": 0, "in_progress": 1})
            if path.endswith("/previews"):
                return httpx.Response(200, json=records)
            if path.endswith("/i/7"):
                return httpx.Response(200, json={"item_id": 7, "batch_id": "b1", "status": "in_progress"})
            return httpx.Response(404, json={"detail": "not found"})

        monkeypatch.setattr(mod, "http_client", httpx.AsyncClient(
            base_url="http://invokeai.test", transport=httpx.MockTransport(backend)))
        monkeypatch.setattr(mod, "_ITEM_IDS", {"b1": 7})
        return mod, requests

    return make


def _call(mod, include_media="preview"):
    async def run():
        async with Client(mod.mcp) as client:
            return await client.call_tool_mcp(
                "get_generation_result", {"batch_id": "b1", "wait_seconds": 0, "include_media": include_media})

    result = asyncio.run(run())
    assert not result.is_error, result.content
    assert _wire(result) <= mod.MAX_TOOL_RESPONSE_BYTES
    return result.content


def _frame(content):
    return Image.open(io.BytesIO(base64.b64decode(content[1].data)))


def _text_only(content):
    assert [c.type for c in content] == ["text"]
    assert "still being generated" in content[0].text and "Current step: Denoising 50%" in content[0].text
    assert NOTE not in content[0].text


@pytest.mark.parametrize("include_media", ["preview", "inline"])
def test_the_frame_is_attached_and_enlarged(setup, include_media):
    mod, requests = setup([_record(7, _url(_picture()))])
    content = _call(mod, include_media)
    assert [c.type for c in content] == ["text", "image"]
    assert NOTE in content[0].text and "not the result" in content[0].text
    assert "Do not queue it again" in content[0].text
    frame = _frame(content)
    assert content[1].mimeType == "image/jpeg" and frame.format == "JPEG" and frame.size == (512, 295)
    assert len([p for p in requests if p.endswith("/previews")]) == 1


def test_a_large_frame_is_reduced(setup):
    mod, _ = setup([_record(7, _url(_picture((1600, 900), "PNG"), "png"))])
    assert _frame(_call(mod)).size == (mod.MAX_PREVIEW_SIDE, 576)


def test_include_media_none_is_text_only(setup):
    mod, _ = setup([_record(7, _url(_picture()))])
    _text_only(_call(mod, "none"))


@pytest.mark.parametrize("data_url", [
    None,
    "",
    12,
    "data:image/jpeg;base64,not base64!",
    "data:image/jpeg;base64," + base64.b64encode(b"not a picture").decode(),
    _url(_picture()[:200]),  # truncated
    _url(_picture(fmt="GIF"), "gif"),
    "https://example.com/frame.jpg",
])
def test_a_missing_or_damaged_frame_leaves_the_text(setup, data_url):
    mod, _ = setup([_record(7, data_url)])
    _text_only(_call(mod))


def test_a_record_without_the_image_field_leaves_the_text(setup):
    mod, _ = setup([{"item_id": 7, "message": "Denoising", "percentage": 0.5}])
    _text_only(_call(mod))


@pytest.mark.parametrize("limit, value", [("MAX_INLINE_UPLOAD_CHARS", 100), ("MAX_INLINE_UPLOAD_PIXELS", 100)])
def test_a_frame_over_the_input_limits_leaves_the_text(setup, monkeypatch, limit, value):
    mod, _ = setup([_record(7, _url(_picture()))])
    monkeypatch.setattr(mod, limit, value)
    _text_only(_call(mod))


def test_the_frame_of_another_batch_is_never_returned(setup):
    mod, _ = setup([_record(8, _url(_picture()))])
    content = _call(mod)
    assert [c.type for c in content] == ["text"] and NOTE not in content[0].text


def test_the_frame_is_matched_by_item_id(setup):
    mod, _ = setup([_record(8, _url(_picture((64, 64)))), _record(7, _url(_picture((104, 60))))])
    assert _frame(_call(mod)).size == (512, 295)


@pytest.mark.parametrize("response", [256 * KIB, None])
def test_an_incompressible_frame_fits_the_response_budget(setup, response):
    mod, _ = setup([_record(7, _url(_picture((800, 800), noise=True)))], response=response)
    assert [c.type for c in _call(mod)] == ["text", "image"]  # _call checks the serialized size


def test_a_frame_that_does_not_fit_the_answer_is_left_out(setup, monkeypatch):
    mod, _ = setup([_record(7, _url(_picture()))])
    monkeypatch.setattr(mod, "_response_bytes", lambda content, structured=False: mod.MAX_TOOL_RESPONSE_BYTES + 1)
    _text_only(_call(mod))


@pytest.mark.parametrize("name, arguments", [
    ("generate_image", {"prompt": "cat"}),
    ("img2img", {"prompt": "cat", "image_path": "a.png"}),
    ("upscale_image", {"image_path": "a.png"}),
    ("generate_video", {"prompt": "cat", "image_path": "a.png"}),
])
def test_other_tools_stay_text_only(setup, monkeypatch, name, arguments):
    mod, _ = setup([_record(7, _url(_picture()))])
    monkeypatch.setattr(mod, "MAX_WAIT_SECONDS", 0.0)

    async def existing(tool, key):
        return "b1"

    monkeypatch.setattr(mod, "_lookup", existing)

    async def run():
        async with Client(mod.mcp) as client:
            return await client.call_tool_mcp(name, {**arguments, "idempotency_key": "k"})

    result = asyncio.run(run())
    assert not result.is_error, result.content
    assert {c.type for c in result.content} == {"text"}
    text = "".join(c.text for c in result.content)
    assert "b1" in text and NOTE not in text

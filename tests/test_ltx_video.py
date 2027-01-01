import asyncio
import importlib
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _model(key, kind, base="ltx-2", **extra):
    return {"key": key, "hash": "h", "name": key, "base": base, "type": kind, **extra}


MODELS = [
    _model("dev", "main", variant="ltx2_dev", format="diffusers"),
    _model("distilled", "main", variant="ltx2_distilled", format="gguf_quantized"),
    _model("gemma", "gemma4_encoder"),
]


def _server(monkeypatch, models=MODELS):
    mod = importlib.reload(importlib.import_module("mcp_server_invokeai.server"))
    queued, uploaded = [], []

    async def fake_list(model_type="main"):
        return [m for m in models if m["type"] == model_type]

    async def fake_enqueue(graph, tool, idempotency_key=None):
        queued.append(graph)
        return {"batch": {"batch_id": "batch-1"}}

    async def fake_upload(path):
        uploaded.append(path)
        return "uploaded.png"

    monkeypatch.setattr(mod, "list_models", fake_list)
    monkeypatch.setattr(mod, "enqueue_graph", fake_enqueue)
    monkeypatch.setattr(mod, "upload_image", fake_upload)
    return mod, queued, uploaded


def _links(graph):
    return {
        (e["source"]["node_id"], e["destination"]["node_id"], e["destination"]["field"]) for e in graph["edges"]
    }


def test_last_frame_selects_ltx_and_is_wired_as_keyframe(monkeypatch):
    mod, queued, uploaded = _server(monkeypatch)
    text = asyncio.run(mod.generate_video("a.png", "turn", seed=7, last_image_path="/tmp/b.png"))

    assert "batch-1" in text
    assert uploaded == ["/tmp/b.png"]
    nodes = queued[0]["nodes"]
    assert nodes["load"]["model"]["key"] == "distilled"
    assert nodes["load"]["component_source"]["key"] == "dev"
    assert nodes["load"]["text_encoder_model"]["key"] == "gemma"
    assert nodes["first"]["frame_index"] == 0
    assert (nodes["last"]["frame_index"], nodes["last"]["image"]["image_name"]) == (-1, "uploaded.png")
    assert (nodes["denoise"]["fps"], nodes["denoise"]["seed"], nodes["denoise"]["schedule"]) == (24, 7, "distilled")
    assert [i for i, n in nodes.items() if not n["is_intermediate"]] == ["save_video"]
    assert ("first", "denoise", "video_conditioning") in _links(queued[0])
    assert ("last", "denoise", "keyframe_conditioning") in _links(queued[0])
    for source, destination, _ in _links(queued[0]):
        assert source in nodes and destination in nodes


def test_ltx_without_last_frame(monkeypatch):
    mod, queued, _ = _server(monkeypatch)
    asyncio.run(mod.generate_video("a.png", "turn", model="ltx-2.5", fps=16))

    assert "last" not in queued[0]["nodes"]
    assert queued[0]["nodes"]["save_video"]["fps"] == 16
    assert not any(field == "keyframe_conditioning" for _, _, field in _links(queued[0]))


@pytest.mark.parametrize("arguments,message", [
    ({"model": "wan-2.2", "last_image_path": "b.png"}, "no last frame"),
    ({"model": "ltx-2.5", "num_frames": 37}, r"8n\+1"),
    ({"model": "ltx-2.5", "width": 848}, "multiples of 32"),
    ({"num_frames": 97}, r"4n\+1"),
])
def test_rejected_before_anything_is_uploaded(monkeypatch, arguments, message):
    mod, queued, uploaded = _server(monkeypatch)
    with pytest.raises(mod.ToolError, match=message):
        asyncio.run(mod.generate_video("/tmp/a.png", "turn", **arguments))
    assert not queued and not uploaded


def test_missing_ltx_model_is_named(monkeypatch):
    mod, queued, _ = _server(monkeypatch, MODELS[:1])
    with pytest.raises(mod.ToolError, match="distilled transformer"):
        asyncio.run(mod.generate_video("a.png", "turn", model="ltx-2.5"))
    assert not queued


def test_time_estimate_does_not_mix_the_models():
    from mcp_server_invokeai import estimate

    def item(kind):
        node = {"type": kind, "width": 64, "height": 64, "num_frames": 9, "steps": 8}
        return {"session": {"graph": {"nodes": {"denoise": node}}}}

    assert estimate.video_work(item("ltx2_denoise")) == estimate.video_work(item("wan_video_denoise"))
    assert estimate.video_kind(item("ltx2_denoise")) != estimate.video_kind(item("wan_video_denoise"))

"""_meta usage of a tool result, read by a gateway that bills for generation."""

import asyncio

from fastmcp import Client

from mcp_server_invokeai import server


def call(monkeypatch, body):
    async def fake(batch_id, wait_seconds, include_media, step_frame=False):
        body(batch_id)
        return [server.TextContent(type="text", text="ok")]

    monkeypatch.setattr(server, "_generation_result", fake)

    async def run():
        async with Client(server.mcp) as client:
            return await client.call_tool("get_generation_result", {"batch_id": "b1"})

    return asyncio.run(run())


def test_usage_is_in_result_meta(monkeypatch):
    result = call(monkeypatch, lambda batch: server._note_usage(batch, state="done", seconds=4.5, kind="image"))
    assert result.meta[server.USAGE_META] == {"job": "b1", "state": "done", "seconds": 4.5, "kind": "image"}


def test_no_meta_without_a_job(monkeypatch):
    result = call(monkeypatch, lambda batch: None)
    assert server.USAGE_META not in (result.meta or {})


def test_completed_batch_notes_run_time(monkeypatch):
    item = {
        "started_at": "2027-01-01 10:00:00.000", "completed_at": "2027-01-01 10:00:12.500",
        "session": {
            "source_prepared_mapping": {"save_image": ["n"]},
            "results": {"n": {"type": "image_output", "image": {"image_name": "a.png"}}},
        },
    }

    async def batch_item(batch_id, queue_id):
        return item

    monkeypatch.setattr(server, "_batch_item", batch_item)
    usage = {}
    token = server._USAGE.set(usage)
    try:
        asyncio.run(server._batch_output("b2"))
    finally:
        server._USAGE.reset(token)
    assert usage == {"job": "b2", "state": "done", "seconds": 12.5, "kind": "image"}

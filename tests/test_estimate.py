"""Current step and time estimate of a pending video; InvokeAI is mocked."""

import asyncio
import json

import httpx
import pytest

from mcp_server_invokeai import estimate
from mcp_server_invokeai import server as mod

NOW = "Mon, 28 Dec 2026 10:02:00 GMT"


def _item(item_id, status, frames=33, started="10:00:00", completed=None):
    node = {"type": "wan_video_denoise", "width": 480, "height": 480, "num_frames": frames, "steps": 4}
    return {
        "item_id": item_id, "batch_id": "b1" if item_id == 9 else "old", "status": status,
        "started_at": f"2026-12-28 {started}.000" if started else None,
        "completed_at": f"2026-12-28 {completed}.000" if completed else None,
        "session": {"graph": {"nodes": {"denoise": node}}},
    }


def _wire(monkeypatch, items):
    def handler(request):
        path = request.url.path
        if path.endswith("/previews"):
            return httpx.Response(200, json=[{"item_id": 9, "message": "Denoising", "percentage": 0.4}])
        if path.endswith("/item_ids"):
            return httpx.Response(200, json={"item_ids": sorted(items, reverse=True)})
        if path.endswith("/item_summaries_by_ids"):
            ids = json.loads(request.content)["item_ids"]
            return httpx.Response(200, json=[{k: v for k, v in items[i].items() if k != "session"} for i in ids])
        return httpx.Response(200, json=items[int(path.rsplit("/", 1)[1])], headers={"date": NOW})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://invokeai.invalid")
    monkeypatch.setattr(mod, "get_client", lambda: client)
    monkeypatch.setattr(mod, "_ITEM_IDS", {"b1": 9})


def _details():
    return asyncio.run(mod._pending_details("b1", "default"))[0]


def test_step_running_time_and_estimate(monkeypatch):
    done = _item(8, "completed", started="09:00:00", completed="09:05:00")
    _wire(monkeypatch, {9: _item(9, "in_progress"), 8: done})
    text = _details()
    assert "Running for 2 min." in text and "Denoising 40%" in text
    assert "about 3 min (rough, from 1 finished video(s))" in text


def test_other_length_is_scaled(monkeypatch):
    done = _item(8, "completed", frames=17, started="09:00:00", completed="09:02:50")
    _wire(monkeypatch, {9: _item(9, "in_progress"), 8: done})  # 10 s a frame: 330 s in all
    assert "Estimated time left: about 4 min" in _details()


@pytest.mark.parametrize("history, expected", [
    ({}, "there is no finished video"),
    ({8: _item(8, "completed", started="09:00:00", completed="09:01:00")}, "longer than usual"),
])
def test_no_estimate_is_said_plainly(monkeypatch, history, expected):
    _wire(monkeypatch, {9: _item(9, "in_progress"), **history})
    assert expected in _details()


def test_queued_job_says_jobs_ahead_are_not_counted(monkeypatch):
    _wire(monkeypatch, {9: _item(9, "pending", started=None)})
    text = _details()
    assert "Not started yet" in text and "Current step" not in text


def test_unreadable_queue_leaves_the_answer_alone(monkeypatch):
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500)), base_url="http://invokeai.invalid")
    monkeypatch.setattr(mod, "get_client", lambda: client)
    monkeypatch.setattr(mod, "_ITEM_IDS", {"b1": 9})
    assert _details() == ""


def test_pending_answer_carries_the_details():
    text = mod._pending_result(mod.GenerationPending("b1", 25, {}, "\nEstimated time left: about 3 min."))[0].text
    assert "about 3 min" in text and estimate.human(200) == "3 min"

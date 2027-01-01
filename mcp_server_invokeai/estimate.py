"""How long a still-running video may take, judged by finished ones on the same InvokeAI."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from statistics import median
from typing import Any, Optional


VIDEO_DENOISERS = ("wan_video_denoise", "ltx2_denoise")


def video_kind(item: dict) -> Optional[str]:
    """Node type of the item's video denoising, else None."""
    try:
        for node in item["session"]["graph"]["nodes"].values():
            if node.get("type") in VIDEO_DENOISERS:
                return node["type"]
    except (KeyError, TypeError, AttributeError):
        pass
    return None


def video_work(item: dict) -> Optional[float]:
    """Width x height x frames x steps of the item's video denoising node, else None."""
    try:
        for node in item["session"]["graph"]["nodes"].values():
            if node.get("type") in VIDEO_DENOISERS:
                work = float(node["width"]) * node["height"] * node["num_frames"] * node["steps"]
                return work if work > 0 else None
    except (KeyError, TypeError, AttributeError, ValueError):
        pass
    return None


def parse_time(value: Any) -> Optional[datetime]:
    """InvokeAI's queue timestamps are UTC, usually without saying so."""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def server_now(date_header: Optional[str]) -> datetime:
    """InvokeAI's own clock when it sends one, so clock skew does not matter."""
    try:
        return parsedate_to_datetime(date_header)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


def duration(item: dict) -> Optional[float]:
    started, completed = parse_time(item.get("started_at")), parse_time(item.get("completed_at"))
    if started is None or completed is None or completed <= started:
        return None
    return (completed - started).total_seconds()


def expected_seconds(work: float, history: list[tuple[float, float]]) -> Optional[float]:
    """history: (work, seconds) of finished videos. Same settings beat scaling."""
    if not history:
        return None
    same = [seconds for done, seconds in history if done == work]
    if same:
        return median(same)
    return median(seconds / done for done, seconds in history) * work


def human(seconds: float) -> str:
    seconds = max(1, round(seconds))
    if seconds < 90:
        return f"{seconds} s"
    return f"{round(seconds / 60)} min"

"""Metrics events and the dashboard summary."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter

import clock
from schemas import MetricEventIn
from store import get_store

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.post("/events")
async def record_event(body: MetricEventIn):
    store = get_store()
    event_id = store.new_id("metric_events")
    store.put("metric_events", event_id, {"event_id": event_id, "ts": clock.now_iso(), **body.model_dump()})
    return {"event_id": event_id, "status": "recorded"}


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def finished_tasks(events: list[dict]) -> list[dict]:
    """Pair each task_complete/task_failed with the latest open task_start of the same session."""
    open_starts: dict[str, dict] = {}
    tasks = []
    for ev in sorted(events, key=lambda e: e["ts"]):
        if ev["event"] == "task_start":
            open_starts[ev["session_id"]] = ev
            continue
        start = open_starts.pop(ev["session_id"], None)
        language = ev["language"] if ev["language"] != "unknown" or not start else start["language"]
        seconds = None
        if start:
            seconds = (clock.parse_ts(ev["ts"]) - clock.parse_ts(start["ts"])).total_seconds()
        tasks.append({"outcome": "completed" if ev["event"] == "task_complete" else "failed",
                      "channel": ev["channel"], "language": language,
                      "actions_count": ev["actions_count"], "seconds": seconds})
    return tasks


@router.get("/summary")
async def summary():
    tasks = finished_tasks(get_store().list("metric_events"))
    done = [t for t in tasks if t["outcome"] == "completed"]
    failed = len(tasks) - len(done)
    return {
        "avg_task_seconds": {
            ch: _avg([t["seconds"] for t in done if t["channel"] == ch and t["seconds"] is not None])
            for ch in ("voice", "form")
        },
        "tasks_completed": len(done),
        "tasks_failed": failed,
        "completion_rate": round(len(done) / len(tasks), 3) if tasks else None,
        "avg_actions_per_task": _avg([t["actions_count"] for t in done]),
        "tasks_by_language": dict(Counter(t["language"] for t in tasks)),
    }

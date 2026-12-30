"""Shared fake Creative engine for the batch tests. No LLM, no renders, no subprocess."""

from __future__ import annotations

from types import SimpleNamespace


from app.creative.contracts import CreativeRequest
from app.studio import batches
from app.studio.creative import requests as requests_service
from app.studio.creative import writers
from app.studio.errors import StudioError


class FakeEngine:
    """Replaces requests_service.create/get. A child stays running for ``ticks`` reads, then ends."""

    def __init__(self, monkeypatch, *, ideas: int = 3, ticks: int = 0, fail_topics=(), paid=False):
        self.ideas = ideas
        self.ticks = ticks
        self.fail_topics = set(fail_topics)
        self.children: dict[str, dict] = {}
        self.created: list[str] = []  # child names, in the order the engine was asked to start them
        self.max_active = 0
        self.consents: list[bool] = []
        monkeypatch.setattr(requests_service, "create", self.create)
        monkeypatch.setattr(requests_service, "get", self.get)
        monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(
            ready=True, writers=[], paid=["fake/paid-model"] if paid else []))
        monkeypatch.setattr(batches, "POLL_SECONDS", 0)
        monkeypatch.setattr(batches.time, "sleep", lambda _s: None)

    def _active(self) -> int:
        return sum(1 for c in self.children.values() if c["reads"] < self.ticks and not c["stopped"])

    def create(self, body):
        if body.build is False:
            topic = " ".join(body.topic.split())
        else:
            topic = " ".join(body.topic.split())
        name = requests_service.folder_name(CreativeRequest(
            topic=topic, count=body.count, duration=body.seconds, aspect_ratio=body.aspect_ratio,
            style=body.style.strip() or "auto", quality="preview"))
        existing = self.children.get(name)
        if existing is not None and existing["reads"] < self.ticks and not existing["stopped"]:
            return SimpleNamespace(id=name)  # still running: the same folder is the same run
        if body.build:
            self.consents.append(bool(body.consent))
            if self._active() > 0:
                raise AssertionError("two heavy children at once")
        self.max_active = max(self.max_active, self._active() + 1)
        self.created.append(name)
        self.children[name] = {"job_id": str(len(self.created)), "body": body, "reads": 0, "stopped": False, "topic": topic,
                               "build": bool(body.build), "fail": topic in self.fail_topics}
        return SimpleNamespace(id=name)

    def get(self, name):
        child = self.children.get(name)
        if child is None:
            raise StudioError(404, "not_found", "Không tìm thấy yêu cầu này.")
        child["reads"] += 1
        active = child["reads"] <= self.ticks and not child["stopped"]
        body = child["body"]
        ideas, videos, errors = [], [], {}
        if not child["build"]:
            ideas = [SimpleNamespace(title=f"Ý tưởng {i}", hook=f"Móc {i}", format="x", duration=30,
                                     method="blender", estimated_cost_usd=0, score=None)
                     for i in range(1, body.count + 1)] if not active else []
        elif not active:
            if child["fail"]:
                videos = [SimpleNamespace(video=None, voice="", score=None, error="Dựng hình lỗi, thử lại.")]
                errors = {"1": "Dựng hình lỗi, thử lại."}
            elif child["stopped"]:
                pass
            else:
                videos = [SimpleNamespace(video={"path": f"{name}/1.mp4"}, voice="Giọng nữ",
                                          score=7.5, error="")]
        state = "running" if active else ("cancelled" if child["stopped"] else "done")
        return SimpleNamespace(id=name, job_id=child["job_id"], state=state, stage="Dựng phim", percent=None,
                               style=body.style or "auto", writers=[{"role": "writer", "provider": "fake",
                                                                    "model": "m"}],
                               ideas=ideas, videos=videos, errors=errors)


def fake_stop(engine: FakeEngine, monkeypatch):
    def stop(key: str) -> bool:
        name = key.removeprefix("request:")
        child = engine.children.get(name)
        if child is None:
            return False
        child["stopped"] = True
        return True
    monkeypatch.setattr(batches.jobs, "stop_run", stop)


def new_batch(count=3, auto=False, consent=False, topic="Tại sao vàng tăng giá?"):
    return batches.create(batches.BatchIn(
        engine="creative", topic=topic, options=batches.BatchOptions(count=count),
        auto=auto, consent=consent))

"""Planning service integration uses mock provider responses, never a real model."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import ApiError
from app.main import create_app
from app.providers.plan import RealPlanProvider

RAW = "标题：讲座。时间：周六14:00。地点：图书馆。主办方：阅读社。正文：欢迎参加。"


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        app_env="test",
        llm_mode="real",
        llm_fallback_to_mock=False,
        llm_local_structured=True,
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_api_key="test",
        llm_model="test",
        data_dir=tmp_path / "data",
        database_path=tmp_path / "test.db",
    )
    with TestClient(create_app(settings)) as session:
        session.post("/api/session").raise_for_status()
        yield session


def create(client):
    response = client.post(
        "/api/v2/plans",
        json={"rawText": RAW, "scenario": "poster", "style": "fresh", "pageCount": 6},
    )
    assert response.status_code == 201
    return response.json()


def response_for(data):
    template = data["candidateTemplates"][0]["id"]
    return {
        "plan": {
            "title": "讲座",
            "theme": {"scenario": "poster", "style": "fresh"},
            "pages": [
                {
                    "index": i,
                    "kind": "cover" if i == 0 else "closing" if i == 5 else "content",
                    "title": "讲座",
                    "body": "欢迎参加。",
                    "templateId": template,
                }
                for i in range(6)
            ],
            "facts": [
                {"id": "time", "kind": "time", "value": "周六14:00"},
                {"id": "location", "kind": "location", "value": "图书馆"},
                {"id": "organizer", "kind": "person", "value": "阅读社"},
            ],
            "warnings": [],
        },
        "missing": [],
        "questions": [],
    }


def test_failure_preserves_draft_and_can_retry(client, monkeypatch):
    calls = []

    async def fake(self, data, settings):
        calls.append(1)
        if len(calls) == 1:
            raise ApiError(503, "PLAN_GENERATION_FAILED", "模型不可用")
        return response_for(data)

    monkeypatch.setattr(RealPlanProvider, "generate", fake)
    plan = create(client)
    path = f"/api/v2/plans/{plan['id']}"
    first = client.post(path + "/generate", json={"expectedRevision": 1})
    assert first.status_code == 503
    after = client.get(path).json()
    assert after["rawText"] == RAW and after["revision"] == 1 and after["plan"] is None
    second = client.post(path + "/generate", json={"expectedRevision": 1})
    assert second.status_code == 200 and second.json()["analysisMode"] == "real"


def test_edit_while_provider_running_rejects_stale_result(client, monkeypatch):
    started, resume = threading.Event(), threading.Event()

    async def delayed(self, data, settings):
        started.set()
        assert await asyncio.to_thread(resume.wait, 10)
        return response_for(data)

    monkeypatch.setattr(RealPlanProvider, "generate", delayed)
    plan = create(client)
    path = f"/api/v2/plans/{plan['id']}"
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, path + "/generate", json={"expectedRevision": 1})
        try:
            assert started.wait(5)
            changed = client.patch(path, json={"expectedRevision": 1, "pageCount": 4})
            assert changed.status_code == 200
        finally:
            resume.set()
        response = future.result(timeout=10)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_REVISION_CONFLICT"
    current = client.get(path).json()
    assert current["pageCount"] == 4 and current["plan"] is None and current["rawText"] == RAW

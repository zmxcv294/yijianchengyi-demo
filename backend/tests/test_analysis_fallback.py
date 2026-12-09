"""Single-page fallback uses fake HTTP and isolated, revision-bound task storage."""

import asyncio
import copy
import json
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker

from app.config import Settings
from app.errors import ApiError
from app.main import create_app
from app.models.analysis import Analysis
from app.providers.chat_completions import ChatCompletionsProvider
from app.providers.mock import MockProvider
from app.services import analysis
from app.services.templates import load_templates

ROOT = Path(__file__).resolve().parents[2]
NOTICE = "真实模型暂不可用，已自动回退 Mock："


@pytest.fixture
def prepared():
    template = next(item for item in load_templates() if item["id"] == "poster-fresh-v1")
    sample = json.loads((ROOT / "examples/campus-event-complete.json").read_text(encoding="utf-8"))
    task = {
        **sample,
        "fields": dict.fromkeys(("title", "subtitle", "body", "time", "location", "organizer"), ""),
        "userEditedFields": [],
    }
    payload = asyncio.run(
        MockProvider().analyze(task, [template], template, Settings(_env_file=None, llm_mode="mock"))
    )
    payload["warnings"] = []
    return task, template, payload


def settings(**changes):
    return Settings(
        _env_file=None,
        **{
            "app_env": "test",
            "llm_mode": "real",
            "llm_base_url": "https://model.invalid/v1",
            "llm_api_key": "test-only-key",
            "llm_model": "fallback-test-model",
            "llm_max_retries": 0,
            "llm_fallback_to_mock": True,
            **changes,
        },
    )


def fake_http(monkeypatch, handler):
    provider = ChatCompletionsProvider(httpx.MockTransport(handler))
    monkeypatch.setattr(analysis, "ChatCompletionsProvider", lambda: provider)


def envelope(payload):
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(payload)}}]
    }


def run(prepared, config):
    task, template, _ = prepared
    return asyncio.run(analysis.analyze(task, [template], template, config))


def forbid_mock(monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("Mock must not run")

    monkeypatch.setattr(MockProvider, "analyze", forbidden)


def assert_fallback(result):
    assert result.analysis_mode == "mock"
    assert result["warnings"][0].startswith(NOTICE)
    assert all("未调用真实大模型" not in warning for warning in result["warnings"])
    assert len(result["warnings"]) <= 20
    assert "analysisMode" not in result and "analysis_mode" not in result
    Analysis.model_validate(result)


def test_real_success_keeps_real_mode_and_never_calls_mock(prepared, monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=envelope(prepared[2]))

    fake_http(monkeypatch, handler)
    forbid_mock(monkeypatch)
    result = run(prepared, settings())
    assert result.analysis_mode == "real"
    assert result == prepared[2]
    assert len(requests) == 1
    assert not any(warning.startswith(NOTICE) for warning in result["warnings"])
    Analysis.model_validate(json.loads(json.dumps(result)))


@pytest.mark.parametrize("failure", ["unavailable", "invalid_json", "invalid_schema"])
def test_provider_failure_returns_valid_explicit_mock(prepared, monkeypatch, failure):
    requests = []

    def handler(request):
        requests.append(request)
        if failure == "unavailable":
            return httpx.Response(503, json={"error": "upstream-secret-not-for-users"})
        content = "not json" if failure == "invalid_json" else json.dumps({"fields": {}})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    fake_http(monkeypatch, handler)
    original = copy.deepcopy(prepared[0])
    result = run(prepared, settings())
    assert_fallback(result)
    assert result["fields"] == prepared[2]["fields"]
    assert result["facts"] == prepared[2]["facts"]
    assert len(requests) == 1
    assert prepared[0] == original
    assert "upstream-secret-not-for-users" not in json.dumps(result)


def test_overall_deadline_cancels_real_before_mock(prepared, monkeypatch):
    events = []

    async def handler(_request):
        events.append("real-started")
        try:
            await asyncio.Event().wait()
        finally:
            events.append("real-cancelled")

    original = MockProvider.analyze

    async def mock(self, *args):
        events.append("mock-started")
        return await original(self, *args)

    fake_http(monkeypatch, handler)
    monkeypatch.setattr(MockProvider, "analyze", mock)
    result = run(prepared, settings(llm_fallback_timeout_seconds=0.02, llm_timeout_seconds=1))
    assert_fallback(result)
    assert events == ["real-started", "real-cancelled", "mock-started"]


@pytest.mark.parametrize("failure,code", [("unavailable", "MODEL_UNAVAILABLE"), ("invalid", "MODEL_OUTPUT_INVALID")])
def test_disabled_fallback_preserves_real_error(prepared, monkeypatch, failure, code):
    def handler(_request):
        return (
            httpx.Response(503)
            if failure == "unavailable"
            else httpx.Response(200, json={"choices": []})
        )

    fake_http(monkeypatch, handler)
    forbid_mock(monkeypatch)
    with pytest.raises(ApiError) as caught:
        run(prepared, settings(llm_fallback_to_mock=False))
    assert caught.value.status_code == 503 and caught.value.code == code


def test_initial_mock_never_constructs_real_provider(prepared, monkeypatch):
    def forbidden():
        raise AssertionError("Real provider must not be constructed")

    monkeypatch.setattr(analysis, "ChatCompletionsProvider", forbidden)
    result = run(prepared, settings(llm_mode="mock"))
    assert result.analysis_mode == "mock"
    assert "未调用真实大模型" in result["warnings"][0]
    assert not any(warning.startswith(NOTICE) for warning in result["warnings"])


def test_explicit_capacity_422_does_not_call_model_or_mock(prepared, monkeypatch):
    task, _, _ = prepared
    task["fields"]["body"] = "长" * 161
    task["userEditedFields"] = ["body"]

    def forbidden(_request):
        raise AssertionError("Preflight must reject before HTTP")

    fake_http(monkeypatch, forbidden)
    forbid_mock(monkeypatch)
    with pytest.raises(ApiError) as caught:
        run(prepared, settings())
    assert caught.value.status_code == 422 and caught.value.code == "TEXT_OVERFLOW"


def test_mock_capacity_failure_is_not_hidden_by_fallback(prepared, monkeypatch):
    prepared[0]["rawText"] = "标题：活动。正文：" + "长" * 161
    fake_http(monkeypatch, lambda _request: httpx.Response(503))
    with pytest.raises(ApiError) as caught:
        run(prepared, settings())
    assert caught.value.status_code == 422 and caught.value.code == "TEXT_OVERFLOW"


def test_mock_programming_failure_is_not_swallowed(prepared, monkeypatch):
    fake_http(monkeypatch, lambda _request: httpx.Response(503))

    async def broken(*_args):
        raise RuntimeError("mock implementation failure")

    monkeypatch.setattr(MockProvider, "analyze", broken)
    with pytest.raises(RuntimeError, match="mock implementation failure"):
        run(prepared, settings())


def wait_job(client, job):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{job['id']}")
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] not in {"queued", "running"}:
            return job
        time.sleep(0.01)
    raise AssertionError(f"Analysis did not finish: {job}")


def test_task_api_persists_actual_mock_mode_and_requires_current_confirmation(tmp_path, monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(503)

    fake_http(monkeypatch, handler)
    config = settings(data_dir=tmp_path / "data", database_path=tmp_path / "tasks.db")
    with TestClient(create_app(config)) as client:
        assert client.post("/api/session").status_code == 200
        payload = json.loads((ROOT / "examples/campus-event-complete.json").read_text(encoding="utf-8"))
        response = client.post("/api/tasks", json=payload)
        assert response.status_code == 201, response.text
        task = response.json()
        response = client.patch(
            f"/api/tasks/{task['id']}",
            json={"expectedRevision": task["revision"], "templateId": "poster-fresh-v1"},
        )
        assert response.status_code == 200, response.text
        task = response.json()
        source_revision = task["revision"]
        response = client.post(
            f"/api/tasks/{task['id']}/analyze",
            json={"expectedRevision": source_revision},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 202, response.text
        job = wait_job(client, response.json())
        assert job["status"] == "succeeded", job
        task = client.get(f"/api/tasks/{task['id']}").json()
        assert task["analysisMode"] == "mock"
        assert task["analysis"]["warnings"][0].startswith(NOTICE)
        assert all("未调用真实大模型" not in warning for warning in task["analysis"]["warnings"])
        assert task["revision"] == source_revision + 1
        assert job["result"] == {"appliedRevision": task["revision"]}
        assert task["confirmedRevision"] is None and task["phase"] == "needs_confirmation"
        assert len(requests) == 1
        contract = json.loads((ROOT / "contracts/openapi.json").read_text(encoding="utf-8"))
        Draft202012Validator(
            {**contract["components"]["schemas"]["Task"], "components": contract["components"]},
            format_checker=FormatChecker(),
        ).validate(task)
        with client.app.state.studio.db.transaction() as connection:
            stored = connection.execute(
                "SELECT analysis_mode,analysis_json FROM tasks WHERE id=?", (task["id"],)
            ).fetchone()
        assert stored["analysis_mode"] == "mock"
        assert json.loads(stored["analysis_json"]) == task["analysis"]
        facts = [fact["id"] for fact in task["analysis"]["facts"]]
        response = client.post(
            f"/api/tasks/{task['id']}/confirm",
            json={"expectedRevision": source_revision, "confirmedFactIds": facts},
        )
        assert response.status_code == 409 and response.json()["error"]["code"] == "REVISION_CONFLICT"
        response = client.post(
            f"/api/tasks/{task['id']}/confirm",
            json={"expectedRevision": task["revision"], "confirmedFactIds": []},
        )
        assert response.status_code == 409 and response.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
        response = client.post(
            f"/api/tasks/{task['id']}/confirm",
            json={"expectedRevision": task["revision"], "confirmedFactIds": facts},
        )
        assert response.status_code == 200, response.text
        confirmed = response.json()
        assert confirmed["confirmedRevision"] == task["revision"]
        response = client.patch(
            f"/api/tasks/{task['id']}",
            json={"expectedRevision": task["revision"], "rawText": payload["rawText"] + "欢迎参加。"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["confirmedRevision"] is None
        assert response.json()["analysisMode"] is None

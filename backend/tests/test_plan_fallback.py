"""Planning fallback keeps revision, fact and confirmation boundaries intact.

All model calls use a fake provider; no API key or upstream network is needed.
"""

import asyncio
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import ApiError
from app.main import create_app
from app.models.plans import PlanPatch
from app.services import plans, projects

NOTICE_PREFIX = "真实模型暂不可用，已自动回退 Mock："
RAW = (
    "标题：秋日读书会。时间：周六。地点：图书馆。主办方：阅读社。"
    "正文：欢迎参加。分享阅读。好书交换。作者分享。自由讨论。活动结束。"
)


class FakePlanProvider:
    def __init__(self, *, result=None, error=None, delay=0, before_result=None):
        self.result = result
        self.error = error
        self.delay = delay
        self.before_result = before_result
        self.calls = []
        self.cancelled = False

    async def generate(self, data, settings):
        self.calls.append(deepcopy(data))
        if self.before_result is not None:
            self.before_result()
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        if self.error is not None:
            raise self.error
        return deepcopy(self.result)


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        app_env="test",
        llm_mode="real",
        llm_base_url="https://model.example.invalid/v1",
        llm_api_key="test-key",
        llm_model="fake-plan-model",
        llm_fallback_to_mock=True,
        llm_fallback_timeout_seconds=0.05,
        data_dir=tmp_path / "data",
        database_path=tmp_path / "app.db",
    )
    with TestClient(create_app(settings)) as active:
        assert active.post("/api/session").status_code == 200
        yield active


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def create(client, raw=RAW, pages=3):
    return ok(client.post("/api/v2/plans", json={
        "rawText": raw, "scenario": "article_image", "pageCount": pages,
    }), 201)


def generate(client, plan):
    return client.post(f"/api/v2/plans/{plan['id']}/generate", json={
        "expectedRevision": plan["revision"],
    })


def confirm(client, plan):
    return client.post(f"/api/v2/plans/{plan['id']}/confirm", json={
        "expectedRevision": plan["revision"],
        "confirmedFactIds": [fact["id"] for fact in plan["plan"]["facts"]],
    })


def install_provider(monkeypatch, **kwargs):
    fake = FakePlanProvider(**kwargs)
    monkeypatch.setattr(plans, "RealPlanProvider", lambda: fake)
    return fake


def unavailable():
    return ApiError(503, "PLAN_GENERATION_FAILED", "模型暂时不可用")


def forbid_mock(monkeypatch):
    def unexpected(*args):
        raise AssertionError("本场景不允许回退 Mock")

    monkeypatch.setattr(plans, "_build_mock_plan", unexpected)


def assert_draft_preserved(client, plan):
    current = ok(client.get(f"/api/v2/plans/{plan['id']}"))
    assert current["revision"] == plan["revision"]
    assert current["rawText"] == plan["rawText"]
    assert current["status"] == "draft"
    assert current["plan"] is None and current["analysisMode"] is None
    assert current["confirmedRevision"] is None


def real_result():
    return {
        "plan": {
            "title": "秋日读书会",
            "theme": {"scenario": "article_image", "style": "modern"},
            "pages": [
                {"index": index, "kind": kind, "title": "秋日读书会", "body": body,
                 "templateId": "article-image-modern-v2"}
                for index, (kind, body) in enumerate([
                    ("cover", "欢迎参加。"), ("content", "分享阅读。"),
                    ("closing", "活动结束。"),
                ])
            ],
            "facts": [
                {"id": "time", "kind": "time", "value": "周六"},
                {"id": "location", "kind": "location", "value": "图书馆"},
                {"id": "organizer", "kind": "person", "value": "阅读社"},
            ],
            "warnings": ["请核对真实规划结果。"],
        },
        "missing": [],
        "questions": [],
    }


def test_real_success_keeps_real_mode_without_fallback_notice(client, monkeypatch):
    fake = install_provider(monkeypatch, result=real_result())
    forbid_mock(monkeypatch)
    generated = ok(generate(client, create(client)))
    assert generated["analysisMode"] == "real"
    assert generated["status"] == "needs_confirmation"
    assert generated["plan"]["warnings"] == ["请核对真实规划结果。"]
    assert len(fake.calls) == 1
    assert fake.calls[0]["candidateTemplates"][0]["id"] == "article-image-modern-v2"


@pytest.mark.parametrize("failure", ["unavailable", "deadline"])
def test_model_failure_falls_back_with_honest_mode_and_notice(client, monkeypatch, failure):
    fake = install_provider(
        monkeypatch, error=unavailable(), delay=1 if failure == "deadline" else 0,
    )
    draft = create(client)
    generated = ok(generate(client, draft))
    assert generated["revision"] == draft["revision"] + 1
    assert generated["analysisMode"] == "mock"
    assert generated["status"] == "needs_confirmation"
    assert generated["confirmedRevision"] is None
    assert generated["plan"]["warnings"][0].startswith(NOTICE_PREFIX)
    assert generated["missing"] == [] and generated["questions"] == []
    assert len(fake.calls) == 1
    assert fake.cancelled is (failure == "deadline")
    stored = ok(client.get(f"/api/v2/plans/{draft['id']}"))
    assert stored["plan"] == generated["plan"]


def test_disabled_fallback_preserves_strict_503_and_draft(client, monkeypatch):
    studio = client.app.state.studio
    monkeypatch.setattr(studio, "settings", studio.settings.model_copy(update={
        "llm_fallback_to_mock": False,
    }))
    install_provider(monkeypatch, error=unavailable())
    forbid_mock(monkeypatch)
    draft = create(client)
    response = generate(client, draft)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "PLAN_GENERATION_FAILED"
    assert_draft_preserved(client, draft)


@pytest.mark.parametrize("status,code", [
    (422, "PLAN_INVALID"), (409, "PLAN_REVISION_CONFLICT"), (503, "DATABASE_UNAVAILABLE"),
])
def test_business_and_unrelated_errors_do_not_fall_back(client, monkeypatch, status, code):
    install_provider(monkeypatch, error=ApiError(status, code, "请求不能完成"))
    forbid_mock(monkeypatch)
    draft = create(client)
    response = generate(client, draft)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert_draft_preserved(client, draft)


def test_invalid_real_document_is_rejected_without_retrying_mock(client, monkeypatch):
    result = real_result()
    result["plan"]["facts"][0]["value"] = "原文没有的时间"
    install_provider(monkeypatch, result=result)
    forbid_mock(monkeypatch)
    draft = create(client)
    response = generate(client, draft)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FACT_MISSING"
    assert_draft_preserved(client, draft)


@pytest.mark.parametrize("raw,pages,missing", [
    ("标题：秋日读书会。正文：欢迎参加。分享阅读。好书交换。", 3,
     {"time", "location", "organizer"}),
    ("标题：秋日读书会。时间：周六。地点：图书馆。主办方：阅读社。正文：欢迎参加。", 6,
     {"body"}),
])
def test_fallback_missing_facts_or_body_still_requires_input(
    client, monkeypatch, raw, pages, missing,
):
    install_provider(monkeypatch, error=unavailable())
    generated = ok(generate(client, create(client, raw, pages)))
    assert generated["analysisMode"] == "mock"
    assert generated["status"] == "needs_input"
    assert missing <= set(generated["missing"])
    assert missing <= {question["field"] for question in generated["questions"]}
    assert generated["plan"]["warnings"][0].startswith(NOTICE_PREFIX)
    assert len(generated["plan"]["warnings"]) > 1
    response = confirm(client, generated)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_NOT_READY"


def test_fallback_general_deck_needs_no_event_facts_and_keeps_fallback_origin(
    client, monkeypatch,
):
    raw = (
        "标题：中小企业数字化转型。正文：分析企业的日常成本。识别自动化机会。"
        "汇总订单与库存。梳理客户服务流程。核对风险。提出后续改进建议。"
    )
    install_provider(monkeypatch, error=unavailable())
    generated = ok(generate(client, create(client, raw, 6)))
    assert generated["analysisMode"] == "mock"
    assert generated["status"] == "needs_confirmation"
    assert generated["missing"] == [] and generated["questions"] == []
    assert generated["plan"]["facts"] == []
    assert generated["plan"]["warnings"][0].startswith(NOTICE_PREFIX)
    assert [page["title"] for page in generated["plan"]["pages"]] == [
        "中小企业数字化转型", "第 2 页", "第 3 页", "第 4 页", "第 5 页", "第 6 页",
    ]
    confirmed = confirm(client, generated)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["analysisMode"] == "mock"


def test_fallback_still_rejects_overflowing_outline(client, monkeypatch):
    install_provider(monkeypatch, error=unavailable())
    draft = create(client)
    draft = ok(client.patch(f"/api/v2/plans/{draft['id']}", json={
        "expectedRevision": draft["revision"],
        "outline": [{"title": "秋日读书会", "body": "长" * 1000}] * 3,
    }))
    response = generate(client, draft)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PLAN_INVALID"
    assert_draft_preserved(client, draft)


def test_fallback_result_still_requires_original_fact_values(client, monkeypatch):
    install_provider(monkeypatch, error=unavailable())
    original = plans._build_mock_plan

    def invalid(service, row):
        plan, missing, questions = original(service, row)
        plan["facts"][0]["value"] = "原文没有的时间"
        return plan, missing, questions

    monkeypatch.setattr(plans, "_build_mock_plan", invalid)
    draft = create(client)
    response = generate(client, draft)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FACT_MISSING"
    assert_draft_preserved(client, draft)


@pytest.mark.parametrize("original,replacement", [
    ("时间：周六。", "时间：周六。活动时间：周日。"),
    ("地点：图书馆。", "地点：图书馆。活动地点：礼堂。"),
    ("主办方：阅读社。", "主办方：阅读社。组织方：学生会。"),
])
def test_fallback_rejects_conflicting_source_facts(client, monkeypatch, original, replacement):
    install_provider(monkeypatch, error=unavailable())
    draft = create(client, RAW.replace(original, replacement))
    response = generate(client, draft)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PLAN_INVALID"
    assert_draft_preserved(client, draft)


def test_fallback_cannot_overwrite_a_revision_changed_during_model_call(client, monkeypatch):
    draft = create(client)
    studio = client.app.state.studio
    with studio.db.transaction() as connection:
        owner = connection.execute("SELECT owner_session_id FROM plans WHERE id=?",
                                   (draft["id"],)).fetchone()[0]
    updated_text = RAW.replace("秋日读书会", "冬日读书会")

    def concurrent_edit():
        # A separate short transaction must remain possible while the provider runs.
        plans.update(studio, owner, draft["id"], PlanPatch(
            expected_revision=draft["revision"], raw_text=updated_text,
        ))

    install_provider(monkeypatch, error=unavailable(), before_result=concurrent_edit)
    response = generate(client, draft)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_REVISION_CONFLICT"
    current = ok(client.get(f"/api/v2/plans/{draft['id']}"))
    assert current["revision"] == 2 and current["rawText"] == updated_text
    assert current["plan"] is None and current["analysisMode"] is None


def test_fallback_confirmation_snapshot_and_from_plan_keep_mock_origin(client, monkeypatch):
    install_provider(monkeypatch, error=unavailable())
    # This test checks persisted page creation; rendering has separate deck tests.
    monkeypatch.setattr(projects, "render_pages", lambda *args: {
        "queued": [], "skipped": [], "failed": [],
    })
    generated = ok(generate(client, create(client)))
    notice = generated["plan"]["warnings"][0]
    incomplete = client.post(f"/api/v2/plans/{generated['id']}/confirm", json={
        "expectedRevision": generated["revision"], "confirmedFactIds": ["time"],
    })
    assert incomplete.status_code == 422
    assert incomplete.json()["error"]["code"] == "FACT_MISSING"
    confirmed = ok(confirm(client, generated))
    assert confirmed["analysisMode"] == "mock"
    assert confirmed["confirmedRevision"] == generated["revision"]
    assert confirmed["plan"]["warnings"][0] == notice
    snapshot = ok(client.get(f"/api/v2/plans/{generated['id']}/snapshot"))
    assert snapshot["snapshot"]["warnings"][0] == notice
    created = ok(client.post("/api/v2/projects/from-plan", json={
        "planId": confirmed["id"], "expectedRevision": confirmed["revision"],
    }), 201)
    assert created["project"]["source"] == {
        "planId": confirmed["id"], "planRevision": confirmed["revision"], "analysisMode": "mock",
    }
    assert len(created["project"]["pages"]) == 3
    for page in created["project"]["pages"]:
        task = ok(client.get(f"/api/tasks/{page['id']}"))
        assert task["analysisMode"] == "mock"
        assert task["confirmedRevision"] == task["revision"]
        assert task["analysis"]["warnings"][0] == notice
    assert ok(client.get(f"/api/v2/plans/{generated['id']}"))["plan"]["warnings"][0] == notice


def test_fallback_does_not_bypass_session_ownership(client, monkeypatch):
    fake = install_provider(monkeypatch, error=unavailable())
    confirmed = ok(confirm(client, ok(generate(client, create(client)))))
    client.cookies.clear()
    assert client.post("/api/session").status_code == 200
    identifier = confirmed["id"]
    responses = [
        client.get(f"/api/v2/plans/{identifier}"),
        client.get(f"/api/v2/plans/{identifier}/snapshot"),
        generate(client, confirmed),
        confirm(client, confirmed),
        client.post("/api/v2/projects/from-plan", json={
            "planId": identifier, "expectedRevision": confirmed["revision"],
        }),
    ]
    assert all(response.status_code == 404 for response in responses)
    assert ok(client.get("/api/v2/plans"))["items"] == []
    assert len(fake.calls) == 1

"""Provider tests use synthetic data and never call a model."""

import asyncio
import copy
import json
import re

import httpx
import pytest

from app.config import Settings
from app.errors import ApiError
from app.providers.plan import RealPlanProvider

SIX_CLAUSES = "讲座背景，阅读方法，校园实践，学习问题，同学交流，参与方式并感谢大家。"


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        llm_mode="real",
        llm_local_structured=True,
        # These fixtures return plan_result, even if the host opts into CPU outlines.
        llm_cpu_compact=False,
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_api_key="test",
        llm_model="test-model",
        llm_plan_timeout_seconds=120,
    )


@pytest.fixture
def plan_input():
    return {
        "rawText": "标题：科学讲座。时间：周六14:00。地点：图书馆。主办方：阅读社。正文：欢迎参加。",
        "scenario": "poster",
        "style": "fresh",
        "pageCount": 6,
        "candidateTemplates": [
            {
                "id": "poster-fresh-v1",
                "scenario": "poster",
                "style": "fresh",
                "titleMaxChars": 24,
                "bodyMaxChars": 160,
            }
        ],
        "outline": [],
    }


@pytest.fixture
def result():
    return {
        "plan": {
            "title": "科学讲座",
            "theme": {"scenario": "poster", "style": "fresh"},
            "pages": [
                {
                    "index": i,
                    "kind": "cover" if i == 0 else "closing" if i == 5 else "content",
                    "title": "科学讲座",
                    "body": "欢迎参加。",
                    "templateId": "poster-fresh-v1",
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


def invoke(plan_input, settings, handler):
    return asyncio.run(
        RealPlanProvider(httpx.MockTransport(handler)).generate(plan_input, settings)
    )


def envelope(value, finish="stop"):
    return {
        "choices": [
            {"finish_reason": finish, "message": {"content": json.dumps(value, ensure_ascii=False)}}
        ]
    }


def test_six_page_request_uses_schema_and_independent_budget(plan_input, result, settings):
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json=envelope(result))

    assert invoke(plan_input, settings, handler) == result
    assert len(calls) == 1
    assert calls[0]["max_tokens"] == 4096
    assert calls[0]["reasoning_effort"] == "none"
    assert calls[0]["response_format"]["type"] == "json_schema"
    schema = calls[0]["response_format"]["json_schema"]["schema"]
    pages = schema["$defs"]["PlanDocument"]["properties"]["pages"]
    assert pages["minItems"] == pages["maxItems"] == 6


@pytest.mark.parametrize(
    "mutation",
    [
        "count",
        "index",
        "template",
        "overflow",
        "invented_fact",
        "extra",
        "empty_body",
        "invented_activity",
        "markup",
    ],
)
def test_invalid_output_fails_closed(plan_input, result, settings, mutation):
    value = copy.deepcopy(result)
    if mutation == "count":
        value["plan"]["pages"].pop()
    if mutation == "index":
        value["plan"]["pages"][1]["index"] = 5
    if mutation == "template":
        value["plan"]["pages"][0]["templateId"] = "other"
    if mutation == "overflow":
        value["plan"]["pages"][1]["body"] = "字" * 161
    if mutation == "invented_fact":
        value["plan"]["facts"].append({"id": "cost", "kind": "amount", "value": "99元"})
    if mutation == "extra":
        value["plan"]["html"] = "<div>"
    if mutation == "empty_body":
        value["plan"]["pages"][1]["body"] = ""
    if mutation == "invented_activity":
        value["plan"]["pages"][1]["body"] = "包括科学实验和科技制作比赛。"
    if mutation == "markup":
        value["plan"]["pages"][1]["title"] = "<script>标题</script>"
    with pytest.raises(ApiError) as exc:
        invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(value)))
    assert exc.value.code == "PLAN_GENERATION_FAILED"


def test_unambiguous_labeled_fact_is_restored_from_original(plan_input, result, settings):
    result["plan"]["facts"][-1] = {"id": "f003", "kind": "contact", "value": "阅读社"}
    result["missing"] = ["time", "location", "organizer"]
    output = invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))
    assert output["missing"] == []
    assert {"id": "organizer", "kind": "person", "value": "阅读社"} in output["plan"]["facts"]
    assert not any(fact["kind"] == "contact" for fact in output["plan"]["facts"])


def test_conflicting_labeled_facts_do_not_choose_one(plan_input, result, settings):
    plan_input["rawText"] += "时间：周日15:00。"
    with pytest.raises(ApiError) as exc:
        invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))
    assert exc.value.code == "PLAN_GENERATION_FAILED"


def test_explicit_outline_is_not_silently_dropped(plan_input, result, settings):
    plan_input["outline"] = [{"title": "科学讲座", "body": "欢迎参加。"} for _ in range(6)]
    output = invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))
    assert len(output["plan"]["pages"]) == 6
    result["plan"]["pages"][2]["title"] = "其他主题"
    with pytest.raises(ApiError):
        invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))


def test_2b_removes_only_unverifiable_body_and_preserves_source(plan_input, result, settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    original = plan_input["rawText"]
    result["plan"]["pages"][1]["body"] = "欢迎参加。额外编造的活动。"
    out = invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert out["plan"]["pages"][1]["body"] == "欢迎参加。"
    assert any("模型补写" in warning for warning in out["plan"]["warnings"])
    assert plan_input["rawText"] == original


def test_2b_refuses_body_without_verifiable_text_or_title(plan_input, result, settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    result["plan"]["pages"][1]["body"] = "虚构内容。"
    result["plan"]["pages"][1]["title"] = "未知内容"
    with pytest.raises(ApiError):
        invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))


def test_missing_time_is_returned_for_service(plan_input, result, settings):
    plan_input["rawText"] = plan_input["rawText"].replace("时间：周六14:00。", "")
    result["plan"]["facts"] = [fact for fact in result["plan"]["facts"] if fact["id"] != "time"]
    result["missing"] = ["time"]
    result["questions"] = [{"field": "time", "question": "活动时间是什么？"}]
    assert invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))[
        "missing"
    ] == ["time"]


def test_duplicate_missing_fields_are_deduplicated(plan_input, result, settings):
    plan_input["rawText"] = plan_input["rawText"].replace("时间：周六14:00。", "")
    result["plan"]["facts"] = []
    result["missing"] = ["time", "location", "organizer", "organizer"]
    result["questions"] = [{"field": "time", "question": "活动时间是什么？"}]
    out = invoke(plan_input, settings, lambda _: httpx.Response(200, json=envelope(result)))
    assert out["missing"] == ["time"]
    assert {fact["id"] for fact in out["plan"]["facts"]} == {"location", "organizer"}


@pytest.mark.parametrize(
    "response",
    [
        {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]},
        {"choices": [{"finish_reason": "stop", "message": {"content": "{"}}]},
        {"choices": [{"message": {"content": "{}"}}]},
    ],
)
def test_truncated_invalid_or_missing_finish_reason(plan_input, settings, response):
    with pytest.raises(ApiError) as exc:
        invoke(plan_input, settings, lambda _: httpx.Response(200, json=response))
    assert exc.value.code == "PLAN_GENERATION_FAILED"


def test_timeout_is_bounded_and_does_not_fallback(plan_input, settings):
    calls = []

    def handler(req):
        calls.append(1)
        raise httpx.ReadTimeout("timeout", request=req)

    with pytest.raises(ApiError) as exc:
        invoke(plan_input, settings, handler)
    assert exc.value.code == "PLAN_GENERATION_FAILED"
    assert len(calls) == 1


def test_disconnect_is_reported_without_fallback(plan_input, settings):
    def handler(req):
        raise httpx.ConnectError("offline", request=req)

    with pytest.raises(ApiError) as exc:
        invoke(plan_input, settings, handler)
    assert exc.value.code == "PLAN_GENERATION_FAILED"


def test_retry_budget_is_separate_and_bounded(plan_input, settings):
    retry_settings = settings.model_copy(update={"llm_plan_max_retries": 1})
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(ApiError) as exc:
        invoke(plan_input, retry_settings, handler)
    assert exc.value.code == "PLAN_GENERATION_FAILED"
    assert len(calls) == 2


def test_small_model_missing_fact_is_asked_not_invented(plan_input, result, settings):
    settings = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    plan_input["rawText"] = plan_input["rawText"].replace("时间：周六14:00。", "")
    result["plan"]["facts"] = [fact for fact in result["plan"]["facts"] if fact["id"] != "time"]
    actual = invoke(plan_input, settings, lambda req: httpx.Response(200, json=envelope(result)))
    assert "time" in actual["missing"]
    assert any(question["field"] == "time" for question in actual["questions"])
    assert not any(fact["id"] == "time" for fact in actual["plan"]["facts"])
    assert any("重复" in warning for warning in actual["plan"]["warnings"])


def test_small_model_repartitions_labeled_original_without_omission(plan_input, result, settings):
    settings = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    source = SIX_CLAUSES
    plan_input["rawText"] = plan_input["rawText"].replace("欢迎参加。", source)
    titles = ["科学讲座", "阅读方法", "校园实践", "学习问题", "同学交流", "感谢大家"]
    for page, title in zip(result["plan"]["pages"], titles, strict=True):
        page["title"] = title
        page["body"] = "讲座背景。"
    actual = invoke(plan_input, settings, lambda req: httpx.Response(200, json=envelope(result)))
    bodies = [page["body"] for page in actual["plan"]["pages"]]
    assert "".join(bodies) == source
    assert len(set(bodies[1:5])) == 4
    assert any("按原文分配" in warning for warning in actual["plan"]["warnings"])


def test_small_model_does_not_repartition_ambiguous_title(plan_input, result, settings):
    settings = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    source = "背景介绍，科学阅读，科学阅读，校园实践，同学交流，感谢大家。"
    plan_input["rawText"] = plan_input["rawText"].replace("欢迎参加。", source)
    titles = ["科学讲座", "科学阅读", "科学阅读", "校园实践", "同学交流", "感谢大家"]
    for page, title in zip(result["plan"]["pages"], titles, strict=True):
        page["title"] = title
        page["body"] = "背景介绍。"
    actual = invoke(plan_input, settings, lambda req: httpx.Response(200, json=envelope(result)))
    assert all(page["body"] == "背景介绍。" for page in actual["plan"]["pages"])
    assert any("重复" in warning for warning in actual["plan"]["warnings"])
    assert "body" in actual["missing"]
    assert any(question["field"] == "body" for question in actual["questions"])


def test_small_model_preserves_grouped_source_with_unique_page_matches(
    plan_input, result, settings
):
    settings = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    source = (
        "说明活动背景，介绍推荐书目，分享阅读体会，讨论阅读方法，邀请同学交流，总结活动并感谢参与。"
    )
    plan_input["rawText"] = plan_input["rawText"].replace("欢迎参加。", source)
    titles = [
        "科学讲座",
        "活动背景与推荐书目",
        "阅读分享",
        "同学交流",
        "总结活动并感谢参与",
        "科学讲座",
    ]
    bodies = [
        "周六14:00，图书馆。",
        "说明活动背景，介绍推荐书目。",
        "分享阅读体会，讨论阅读方法。",
        "邀请同学交流。",
        "总结活动，感谢参与。",
        "科学讲座。",
    ]
    for page, title, body in zip(result["plan"]["pages"], titles, bodies, strict=True):
        page["title"], page["body"] = title, body
    actual = invoke(plan_input, settings, lambda req: httpx.Response(200, json=envelope(result)))
    body = "".join(page["body"] for page in actual["plan"]["pages"])
    for fragment in source.strip("。").split("，"):
        assert fragment in body
    assert "body" not in actual["missing"]


@pytest.mark.parametrize("case", ["negation", "contact", "partial_repeat", "cover_dump"])
def test_2b_preserves_source_clauses_across_six_pages(plan_input, result, settings, case):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    clauses = [
        "介绍讲座背景，",
        "分享科学阅读方法，",
        "展示校园实践，",
        "讨论学习问题，",
        "邀请同学交流，",
        "致谢参与人员。",
    ]
    if case == "negation":
        clauses[-1] = "本活动不收取费用。"
    if case == "contact":
        clauses[-1] = "电话 138 1234 5678。"
        result["plan"]["facts"].append(
            {"id": "contact", "kind": "contact", "value": "138 1234 5678"}
        )
    plan_input["rawText"] = (
        "标题：科学讲座。正文："
        + "".join(clauses)
        + "时间：周六14:00。地点：图书馆。主办方：阅读社。"
    )
    bodies = clauses.copy()
    if case == "negation":
        bodies[-1] = "收取费用。现场领书。"
    if case == "contact":
        bodies[-1] += "现场领书。"
    if case == "partial_repeat":
        bodies[-2:] = [clauses[-3], "".join(clauses[-2:])]
    if case == "cover_dump":
        bodies = [
            "".join(clauses),
            "科学讲座。",
            "图书馆。",
            "阅读社。",
            "周六14:00。",
            "科学讲座。",
        ]
    for page, body in zip(result["plan"]["pages"], bodies, strict=True):
        page["body"] = body
    actual = invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert [page["body"] for page in actual["plan"]["pages"]] == clauses
    assert actual["missing"] == []


def test_2b_asks_once_for_each_missing_field_only(plan_input, result, settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    text = plan_input["rawText"].replace("时间：周六14:00。", "")
    plan_input["rawText"] = text.replace("欢迎参加。", SIX_CLAUSES)
    result["plan"]["facts"] = [fact for fact in result["plan"]["facts"] if fact["id"] != "time"]
    result["questions"] = [
        {"field": "title", "question": "标题是否正确？"},
        {"field": "body", "question": "能补充正文吗？"},
        {"field": "time", "question": ""},
        {"field": "time", "question": "名称是什么？"},
    ]
    output = invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert output["missing"] == ["time"]
    assert output["questions"] == [{"field": "time", "question": "活动时间是什么？"}]


@pytest.mark.parametrize(
    ("source", "missing"),
    [
        (SIX_CLAUSES, []),
        ("背景介绍，科学阅读，科学阅读，校园实践，同学交流，感谢大家。", ["body"]),
        (
            "说明活动背景，介绍推荐书目，分享阅读体会，讨论阅读方法，邀请同学交流，总结活动并感谢参与。",
            [],
        ),
        (SIX_CLAUSES, ["time"]),
    ],
)
def test_cpu_outline_keeps_six_clauses_and_asks_only_once(plan_input, settings, source, missing):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M", "llm_cpu_compact": True})
    plan_input["rawText"] = plan_input["rawText"].replace("欢迎参加。", source)
    if missing == ["time"]:
        plan_input["rawText"] = plan_input["rawText"].replace("时间：周六14:00。", "")
    clauses = re.findall(r"[^，。]+[，。]", source)
    assert len(clauses) == plan_input["pageCount"]

    def handler(req):
        body = json.loads(req.content)
        schema = body["response_format"]["json_schema"]
        assert schema["name"] == "outline"
        assert json.loads(body["messages"][1]["content"])["sentences"] == clauses
        outline = [{"title": part.rstrip("，。"), "body": part} for part in clauses]
        return httpx.Response(200, json=envelope({"outline": outline}))

    output = invoke(plan_input, local, handler)
    assert [page["body"] for page in output["plan"]["pages"]] == clauses
    assert output["missing"] == missing
    assert [item["field"] for item in output["questions"]] == missing
    if missing == ["time"]:
        assert not any(fact["kind"] == "time" for fact in output["plan"]["facts"])
    if missing == ["body"]:
        assert any("重复" in warning for warning in output["plan"]["warnings"])


def test_cpu_outline_rejects_full_plan_response(plan_input, result, settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M", "llm_cpu_compact": True})
    plan_input["rawText"] = plan_input["rawText"].replace("欢迎参加。", SIX_CLAUSES)

    def handler(req):
        assert json.loads(req.content)["response_format"]["json_schema"]["name"] == "outline"
        return httpx.Response(200, json=envelope(result))

    with pytest.raises(ApiError) as exc:
        invoke(plan_input, local, handler)
    assert exc.value.code == "PLAN_GENERATION_FAILED"


@pytest.mark.parametrize("heading", ["展示三项实践", "展示3项实践", "收取费用"])
def test_2b_blocks_unsupported_quantities_and_dropped_negations(
    plan_input, result, settings, heading
):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    plan_input["rawText"] += "本活动不收取费用。"
    result["plan"]["pages"][2]["title"] = heading
    with pytest.raises(ApiError) as exc:
        invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert exc.value.code == "PLAN_GENERATION_FAILED"


def test_2b_does_not_accept_reversed_meaning_in_unlabelled_body(plan_input, result, settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    plan_input["rawText"] = plan_input["rawText"].replace(
        "正文：欢迎参加。", "欢迎参加。本活动不收取费用。"
    )
    result["plan"]["pages"][1]["body"] = "收取费用。"
    with pytest.raises(ApiError) as exc:
        invoke(plan_input, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert exc.value.code == "PLAN_GENERATION_FAILED"


GENERAL_TITLE = "中小企业数字化转型"
GENERAL_BODIES = [
    "分析企业的日常成本。", "识别自动化机会。", "汇总订单与库存。",
    "梳理客户服务流程。", "核对风险。", "提出后续改进建议。",
]


def general_input():
    return {
        "rawText": "标题：中小企业数字化转型。正文：" + "".join(GENERAL_BODIES),
        "scenario": "article_image",
        "style": "modern",
        "pageCount": 6,
        "candidateTemplates": [{
            "id": "article-image-modern-v2", "scenario": "article_image", "style": "modern",
            "titleMaxChars": 24, "bodyMaxChars": 112,
        }],
        "outline": [],
    }


def general_model_result():
    return {
        "plan": {
            "title": GENERAL_TITLE,
            "theme": {"scenario": "article_image", "style": "modern"},
            "pages": [
                {
                    "index": index,
                    "kind": "cover" if index == 0 else "closing" if index == 5 else "content",
                    "title": GENERAL_TITLE if index == 0 else f"第 {index + 1} 页",
                    "body": GENERAL_BODIES[index],
                    "templateId": "article-image-modern-v2",
                }
                for index in range(6)
            ],
            "facts": [],
            "warnings": [],
        },
        "missing": ["time", "location", "organizer"],
        "questions": [
            {"field": "time", "question": "活动时间是什么？"},
            {"field": "location", "question": "活动地点是什么？"},
            {"field": "organizer", "question": "主办方是谁？"},
        ],
    }


@pytest.mark.parametrize("model", ["test-model", "qwen3.5:2b-q4_K_M"])
def test_real_provider_accepts_general_deck_without_event_facts(model, settings):
    local = settings.model_copy(update={"llm_model": model})
    output = invoke(
        general_input(), local,
        lambda _: httpx.Response(200, json=envelope(general_model_result())),
    )
    assert output["missing"] == []
    assert output["questions"] == []
    assert output["plan"]["facts"] == []
    assert [page["body"] for page in output["plan"]["pages"]] == GENERAL_BODIES


def test_real_provider_reports_specific_empty_general_pages(settings):
    local = settings.model_copy(update={"llm_model": "qwen3.5:2b-q4_K_M"})
    request = general_input()
    request["rawText"] = "标题：研发复盘。正文：分析成本结构。"
    result = general_model_result()
    result["plan"]["title"] = "研发复盘"
    result["plan"]["pages"][0]["title"] = "研发复盘"
    result["plan"]["pages"][0]["body"] = "分析成本结构。"
    for page in result["plan"]["pages"][1:]:
        page["body"] = ""
    output = invoke(request, local, lambda _: httpx.Response(200, json=envelope(result)))
    assert output["missing"] == ["body"]
    assert len(output["questions"]) == 1
    assert output["questions"][0]["field"] == "body"
    assert "第 2" in output["questions"][0]["question"]
    assert "第 6 页" in output["questions"][0]["question"]
    assert output["plan"]["facts"] == []

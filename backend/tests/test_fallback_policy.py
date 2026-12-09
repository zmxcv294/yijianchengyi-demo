"""No live model calls: verify the bounded, explicit fallback policy itself."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.errors import ApiError
from app.providers.fallback import (
    FALLBACK_WARNING_PREFIX,
    fallback_warnings,
    run_with_fallback,
)


def settings(**overrides):
    return Settings(_env_file=None, **{
        "llm_mode": "real", "llm_base_url": "https://model.invalid/v1",
        "llm_api_key": "test-only", "llm_model": "test-model",
        "llm_fallback_to_mock": True, **overrides,
    })


def test_fallback_is_opt_in_and_config_is_still_validated():
    assert Settings(_env_file=None).llm_fallback_to_mock is False
    for value in (0, -1, 61):
        with pytest.raises(ValidationError):
            settings(llm_fallback_timeout_seconds=value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_mode="real", llm_fallback_to_mock=True)


def test_initial_mock_service_never_attempts_real_model(monkeypatch):
    from app.services import analysis

    real, mock = AsyncMock(), AsyncMock(return_value={"warnings": []})
    monkeypatch.setattr(analysis, "ChatCompletionsProvider", lambda: type("Real", (), {"analyze": real})())
    monkeypatch.setattr(analysis, "MockProvider", lambda: type("Mock", (), {"analyze": mock})())
    result = asyncio.run(analysis.analyze({}, [], None, Settings(_env_file=None, llm_fallback_to_mock=True)))
    assert result.analysis_mode == "mock"
    real.assert_not_called()
    mock.assert_awaited_once()


def test_successful_real_is_not_replaced():
    real, mock = AsyncMock(return_value={"real": True}), AsyncMock()
    result, notice = asyncio.run(run_with_fallback(settings(), real, mock))
    assert result == {"real": True} and notice is None
    mock.assert_not_called()


@pytest.mark.parametrize("code", ["MODEL_UNAVAILABLE", "MODEL_OUTPUT_INVALID", "PLAN_GENERATION_FAILED"])
def test_expected_model_errors_fall_back_without_leaking_exception_text(code):
    real = AsyncMock(side_effect=ApiError(503, code, "secret-upstream-token"))
    mock = AsyncMock(return_value={"mock": True})
    result, notice = asyncio.run(run_with_fallback(settings(), real, mock))
    assert result == {"mock": True} and notice.startswith(FALLBACK_WARNING_PREFIX)
    assert "secret-upstream-token" not in notice
    real.assert_awaited_once()
    mock.assert_awaited_once()


def test_whole_real_attempt_is_cancelled_at_deadline_before_mock_runs():
    stopped = []

    async def real():
        try:
            await asyncio.sleep(20)
        finally:
            stopped.append(True)

    async def mock():
        assert stopped == [True]
        return "mock"

    result, notice = asyncio.run(run_with_fallback(
        settings(llm_fallback_timeout_seconds=0.01), real, mock
    ))
    assert result == "mock" and "0.01" in notice


@pytest.mark.parametrize("failure", [
    ApiError(422, "PLAN_INVALID", "输入不合法"),
    ApiError(409, "PLAN_REVISION_CONFLICT", "版本冲突"),
    ApiError(503, "RENDER_FAILED", "不是模型错误"),
    RuntimeError("programming-error"),
    asyncio.CancelledError(),
])
def test_unrelated_errors_and_cancellation_do_not_trigger_mock(failure):
    real, mock = AsyncMock(side_effect=failure), AsyncMock()
    with pytest.raises(type(failure)):
        asyncio.run(run_with_fallback(settings(), real, mock))
    mock.assert_not_called()


def test_disabled_fallback_preserves_strict_failure():
    real, mock = AsyncMock(side_effect=ApiError(503, "MODEL_UNAVAILABLE", "failed")), AsyncMock()
    with pytest.raises(ApiError):
        asyncio.run(run_with_fallback(settings(llm_fallback_to_mock=False), real, mock))
    mock.assert_not_called()


def test_mock_validation_failure_remains_an_error():
    real = AsyncMock(side_effect=ApiError(503, "MODEL_UNAVAILABLE", "failed"))
    mock = AsyncMock(side_effect=ApiError(422, "FIELD_OVERFLOW", "原文过长"))
    with pytest.raises(ApiError) as error:
        asyncio.run(run_with_fallback(settings(), real, mock))
    assert error.value.code == "FIELD_OVERFLOW"


def test_notice_is_first_bounded_and_does_not_claim_no_real_attempt_was_made():
    notice = FALLBACK_WARNING_PREFIX + "连接失败。"
    warnings = fallback_warnings(["当前为Mock：未调用真实大模型。", *[str(i) for i in range(30)]], notice)
    assert warnings[0] == notice and len(warnings) == 20
    assert all("未调用真实大模型" not in item for item in warnings)
